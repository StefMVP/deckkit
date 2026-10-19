#!/usr/bin/env python3
"""Artifact-first improvement loops for DeckKit.

The builder is free to plan and edit. DeckKit owns the edges: immutable source
and render captures, reproducibility checks, anonymous swapped-order packets,
response validation, champion retention, regression locks, and a JSONL trace.
No scalar score selects a deck and no command here edits slide content.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import paths  # noqa: E402
import preference  # noqa: E402


KIT = paths.KIT
SCHEMA = KIT / "spec" / "critic-response.schema.json"
GROUPS = KIT / "spec" / "instruction-groups.json"
GENERATED_TOP_LEVEL = {"renders", ".deckkit", "critique", "node_modules", "__pycache__"}
DELIVERABLE_SUFFIXES = {".pdf", ".pptx"}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def safe_id(value: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    if not clean:
        raise ValueError("id must contain a letter or number")
    return clean


def sha256_bytes(body: bytes) -> str:
    return "sha256:" + hashlib.sha256(body).hexdigest()


def sha256_file(path: pathlib.Path) -> str:
    return sha256_bytes(path.read_bytes())


def atomic_json(path: pathlib.Path, value: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(value, indent=2, sort_keys=True) + "\n"
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        handle.write(body)
        temporary = pathlib.Path(handle.name)
    temporary.replace(path)


def load_json(path: pathlib.Path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text())


def work_root(deck) -> pathlib.Path:
    return deck.dir / ".deckkit" / "improvement"


def state_path(deck) -> pathlib.Path:
    return work_root(deck) / "state.json"


def trace_path(deck) -> pathlib.Path:
    return work_root(deck) / "trace.jsonl"


def trace(deck, action: str, **data) -> None:
    path = trace_path(deck)
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {"at": now(), "action": action, **data}
    with path.open("a") as handle:
        handle.write(json.dumps(row, sort_keys=True) + "\n")


def source_files(deck_dir: pathlib.Path) -> list[pathlib.Path]:
    """Tracked-quality inputs, excluding generated outputs and run state."""
    files = []
    for item in sorted(deck_dir.rglob("*")):
        if not item.is_file():
            continue
        rel = item.relative_to(deck_dir)
        if rel.parts[0] in GENERATED_TOP_LEVEL:
            continue
        if len(rel.parts) == 1:
            if item.suffix.lower() in DELIVERABLE_SUFFIXES:
                continue
            if item.name.endswith(".model.json") or item.name == "variants.html":
                continue
        if item.is_symlink():
            raise ValueError(f"deck source contains a symlink: {rel}")
        files.append(item)
    return files


def tree_manifest(deck_dir: pathlib.Path) -> tuple[str, list[dict]]:
    rows = []
    digest = hashlib.sha256()
    for item in source_files(deck_dir):
        rel = item.relative_to(deck_dir).as_posix()
        body = item.read_bytes()
        file_hash = sha256_bytes(body)
        rows.append({"path": rel, "bytes": len(body), "sha256": file_hash})
        digest.update(rel.encode() + b"\0" + body + b"\0")
    return "sha256:" + digest.hexdigest(), rows


def copy_sources(deck_dir: pathlib.Path, target: pathlib.Path) -> tuple[str, list[dict]]:
    source_hash, rows = tree_manifest(deck_dir)
    for row in rows:
        src = deck_dir / row["path"]
        dst = target / "source" / row["path"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    return source_hash, rows


def render_manifest(render_dir: pathlib.Path) -> tuple[str, list[dict]]:
    rows = []
    digest = hashlib.sha256()
    for item in sorted(render_dir.glob("*.png")):
        body = item.read_bytes()
        row = {"path": item.name, "bytes": len(body), "sha256": sha256_bytes(body)}
        rows.append(row)
        digest.update(item.name.encode() + b"\0" + body + b"\0")
    return "sha256:" + digest.hexdigest(), rows


def deck_command(deck, operation: str) -> subprocess.CompletedProcess:
    command = [sys.executable, str(KIT / "tools" / "slides.py"), operation, deck.dir.name]
    env = dict(os.environ)
    env["SLIDES_DECKS"] = str(deck.dir.parent)
    env["SLIDES_DECK"] = deck.dir.name
    started = time.perf_counter()
    completed = subprocess.run(command, cwd=KIT, env=env, capture_output=True, text=True)
    completed.elapsed_seconds = round(time.perf_counter() - started, 3)
    return completed


def write_log(path: pathlib.Path, completed: subprocess.CompletedProcess) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "$ " + " ".join(str(bit) for bit in completed.args) + "\n\n"
        + completed.stdout + ("\n[stderr]\n" + completed.stderr if completed.stderr else "")
        + f"\n[exit {completed.returncode}; {getattr(completed, 'elapsed_seconds', 0):.3f}s]\n"
    )


def capture(deck, target: pathlib.Path) -> dict:
    """Render twice, compare exact bytes, run deterministic checks, snapshot."""
    target.mkdir(parents=True, exist_ok=True)
    first = deck_command(deck, "render")
    write_log(target / "logs" / "render-1.log", first)
    if first.returncode:
        raise RuntimeError("first render failed; see " + str(target / "logs" / "render-1.log"))
    first_hash, first_rows = render_manifest(deck.renders)
    if not first_rows:
        raise RuntimeError("render produced no PNG artifacts")

    second = deck_command(deck, "render")
    write_log(target / "logs" / "render-2.log", second)
    if second.returncode:
        raise RuntimeError("second render failed; see " + str(target / "logs" / "render-2.log"))
    second_hash, second_rows = render_manifest(deck.renders)
    reproducible = first_hash == second_hash

    audit = deck_command(deck, "audit")
    check = deck_command(deck, "check")
    write_log(target / "logs" / "audit.log", audit)
    write_log(target / "logs" / "check.log", check)

    source_hash, sources = copy_sources(deck.dir, target)
    for row in second_rows:
        src = deck.renders / row["path"]
        dst = target / "renders" / row["path"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    gates = {
        "audit": audit.returncode == 0,
        "check": check.returncode == 0,
        "reproducible_capture": reproducible,
    }
    manifest = {
        "schemaVersion": "1.0",
        "capturedAt": now(),
        "sourceHash": source_hash,
        "renderHash": second_hash,
        "firstRenderHash": first_hash,
        "gates": gates,
        "timingsSeconds": {
            "render1": first.elapsed_seconds,
            "render2": second.elapsed_seconds,
            "audit": audit.elapsed_seconds,
            "check": check.elapsed_seconds,
        },
        "sources": sources,
        "renders": second_rows,
    }
    atomic_json(target / "artifact-manifest.json", manifest)
    return manifest


def quality_bars(deck) -> list[dict]:
    bars = deck.config.get("quality_bars") or []
    return [dict(item) for item in bars]


def improvement_config(deck) -> dict:
    return dict(deck.config.get("improvement") or {})


def run_dir(deck, run_id: str) -> pathlib.Path:
    return work_root(deck) / "runs" / safe_id(run_id)


def new_run_id(source_hash: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{source_hash.split(':')[-1][:8]}"


def default_state() -> dict:
    return {
        "schemaVersion": "1.0",
        "champion": None,
        "qualified": False,
        "whatMustNotRegress": [],
        "activeRun": None,
        "cycleIterations": 0,
        "updatedAt": now(),
    }


def snapshot_summary(manifest: dict, snapshot: pathlib.Path) -> dict:
    return {
        "sourceHash": manifest["sourceHash"],
        "renderHash": manifest["renderHash"],
        "snapshot": str(snapshot.resolve()),
        "gates": manifest["gates"],
        "timingsSeconds": manifest.get("timingsSeconds", {}),
        "capturedAt": manifest["capturedAt"],
    }


def cmd_start(deck, requested_id: str | None, new_cycle: bool = False) -> int:
    state = load_json(state_path(deck), default_state())
    cfg = improvement_config(deck)
    maximum = int(cfg.get("max_iterations", 5))
    if new_cycle:
        state["cycleIterations"] = 0
    if state.get("cycleIterations", 0) >= maximum:
        print(f"STOP: {maximum} challenger iterations without promotion. "
              "Use --new-cycle only after changing the goal, bars, or approach.")
        return 2

    source_hash, _ = tree_manifest(deck.dir)
    rid = safe_id(requested_id) if requested_id else new_run_id(source_hash)
    root = run_dir(deck, rid)
    if root.exists():
        raise ValueError(f"run already exists: {rid}")
    root.mkdir(parents=True)

    if not state.get("champion"):
        manifest = capture(deck, root / "champion")
        if not all(manifest["gates"].values()):
            raise RuntimeError("bootstrap artifact failed a deterministic gate")
        state["champion"] = snapshot_summary(manifest, root / "champion")
        trace(deck, "champion.bootstrap", runId=rid, sourceHash=manifest["sourceHash"])

    run = {
        "schemaVersion": "1.0",
        "runId": rid,
        "phase": "started",
        "createdAt": now(),
        "goal": {
            "outcome": (deck.config.get("contract") or {}).get("outcome"),
            "ask": (deck.config.get("contract") or {}).get("ask"),
        },
        "qualityBars": quality_bars(deck),
        "champion": state["champion"],
        "regressionLocks": state.get("whatMustNotRegress", []),
    }
    atomic_json(root / "run.json", run)
    state["activeRun"] = rid
    state["cycleIterations"] = int(state.get("cycleIterations", 0)) + 1
    state["updatedAt"] = now()
    atomic_json(state_path(deck), state)
    trace(deck, "run.start", runId=rid, championHash=state["champion"]["sourceHash"],
          barIds=[bar.get("id") for bar in run["qualityBars"]])
    print(f"{rid}\n  champion {state['champion']['sourceHash']}\n  edit the deck, then run improve prepare")
    return 0


def copy_render_set(snapshot: pathlib.Path, target: pathlib.Path) -> None:
    src = snapshot / "renders"
    if not src.is_dir():
        raise ValueError(f"snapshot has no renders: {snapshot}")
    target.mkdir(parents=True, exist_ok=True)
    for item in sorted(src.glob("*.png")):
        shutil.copy2(item, target / item.name)


def materialize_bars(deck, bars: list[dict], target: pathlib.Path) -> list[dict]:
    rows = []
    for index, bar in enumerate(bars, 1):
        artifact = pathlib.Path(str(bar.get("artifact", ""))).expanduser()
        if not artifact.is_absolute():
            artifact = deck.dir / artifact
        artifact = artifact.resolve()
        if not artifact.is_file():
            raise ValueError(f"quality bar does not exist: {artifact}")
        bar_id = safe_id(str(bar.get("id") or f"bar-{index}"))
        dst = target / bar_id / artifact.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(artifact, dst)
        rows.append({
            "id": bar_id,
            "quality": bar.get("quality"),
            "scope": bar.get("scope") or ["deck"],
            "artifact": str(dst.relative_to(target.parent)),
            "sha256": sha256_file(dst),
        })
    return rows


def critic_task(run: dict, bars: list[dict], order: str) -> dict:
    return {
        "schemaVersion": "1.0",
        "task": "Blind pairwise artifact comparison",
        "goal": run["goal"],
        "order": order,
        "instructions": [
            "Inspect the actual PNG artifacts in A/ and B/. Do not infer quality from source code or an agent explanation.",
            "Compare against the supplied quality bars compositionally: each bar may represent one constituent quality rather than a complete deck.",
            "Choose the stronger artifact for the stated goal. Do not assign a scalar score.",
            "Return the single largest remaining difference, concrete visual evidence, and qualities the next edit must preserve.",
        ],
        "qualityBars": bars,
        "responseSchema": str(SCHEMA),
        "writeResponseTo": "response.json",
    }


def cmd_prepare(deck, requested_id: str | None) -> int:
    state = load_json(state_path(deck), default_state())
    rid = safe_id(requested_id or state.get("activeRun") or "")
    if not rid:
        raise ValueError("no active run; use improve start first")
    root = run_dir(deck, rid)
    run = load_json(root / "run.json")
    if not run:
        raise ValueError(f"unknown run: {rid}")
    if run.get("phase") != "started":
        raise ValueError(f"run {rid} is {run.get('phase')}, not startable")

    candidate = capture(deck, root / "candidate")
    champion = state.get("champion") or run["champion"]
    if candidate["sourceHash"] == champion["sourceHash"]:
        run.update({"phase": "stopped", "stopReason": "no_artifact_change", "candidate": snapshot_summary(candidate, root / "candidate")})
        atomic_json(root / "run.json", run)
        trace(deck, "run.stop", runId=rid, reason="no_artifact_change")
        print("STOP: candidate is byte-identical to the champion source.")
        return 2

    bars = quality_bars(deck)
    if improvement_config(deck).get("required") and not bars:
        raise ValueError("improvement.required needs at least one quality_bars entry")
    packet = root / "critic-packet"
    bar_rows = materialize_bars(deck, bars, packet / "bars")
    champion_snapshot = pathlib.Path(champion["snapshot"])
    mapping = {
        "ab": {"A": "champion", "B": "candidate"},
        "ba": {"A": "candidate", "B": "champion"},
    }
    for order, slots in mapping.items():
        order_dir = packet / order
        for slot, role in slots.items():
            source = champion_snapshot if role == "champion" else root / "candidate"
            copy_render_set(source, order_dir / slot)
        atomic_json(order_dir / "task.json", critic_task(run, bar_rows, order))
        atomic_json(order_dir / "response.example.json", {
            "WINNER": "A",
            "DECISIVE_GAP": "One sentence naming the largest consequential difference.",
            "EVIDENCE": ["A/02-example.png: observable evidence."],
            "WHAT_MUST_NOT_REGRESS": ["A quality already working that the next edit must preserve."],
        })
    atomic_json(root / "mapping.json", mapping)
    run.update({
        "phase": "prepared",
        "preparedAt": now(),
        "candidate": snapshot_summary(candidate, root / "candidate"),
        "deterministicPass": all(candidate["gates"].values()),
        "criticPacket": str(packet.resolve()),
    })
    atomic_json(root / "run.json", run)
    trace(deck, "run.prepare", runId=rid, candidateHash=candidate["sourceHash"],
          gates=candidate["gates"], packetHash=sha256_file(packet / "ab" / "task.json"))
    print(f"{rid}\n  AB {packet / 'ab'}\n  BA {packet / 'ba'}\n  deterministic gates: "
          + ("PASS" if run["deterministicPass"] else "FAIL"))
    return 0 if run["deterministicPass"] else 2


def validate_response(value: dict) -> dict:
    if not isinstance(value, dict):
        raise ValueError("critic response must be a JSON object")
    required = ["WINNER", "DECISIVE_GAP", "EVIDENCE", "WHAT_MUST_NOT_REGRESS"]
    missing = [key for key in required if key not in value]
    if missing:
        raise ValueError("critic response missing: " + ", ".join(missing))
    winner = str(value["WINNER"]).upper()
    if winner not in ("A", "B", "TIE"):
        raise ValueError("WINNER must be A, B, or TIE")
    gap = value["DECISIVE_GAP"]
    if not isinstance(gap, str) or not gap.strip():
        raise ValueError("DECISIVE_GAP must be one non-empty string")
    for key in ("EVIDENCE", "WHAT_MUST_NOT_REGRESS"):
        if not isinstance(value[key], list) or not all(isinstance(x, str) and x.strip() for x in value[key]):
            raise ValueError(f"{key} must be an array of non-empty strings")
    if not value["EVIDENCE"]:
        raise ValueError("EVIDENCE must name at least one observation from the artifacts")
    return {**value, "WINNER": winner, "DECISIVE_GAP": gap.strip()}


def map_winner(response: dict, mapping: dict) -> str:
    return "tie" if response["WINNER"] == "TIE" else mapping[response["WINNER"]]


def resolve_pair(ab: dict, ba: dict, mapping: dict, deterministic_pass: bool) -> dict:
    ab = validate_response(ab)
    ba = validate_response(ba)
    actual = {"ab": map_winner(ab, mapping["ab"]), "ba": map_winner(ba, mapping["ba"])}
    winner = actual["ab"] if actual["ab"] == actual["ba"] else "tie"
    locks = []
    for response in (ab, ba):
        for item in response["WHAT_MUST_NOT_REGRESS"]:
            if item not in locks:
                locks.append(item)
    return {
        "schemaVersion": "1.0",
        "resolvedAt": now(),
        "orderResults": actual,
        "orderInvariant": actual["ab"] == actual["ba"] and winner != "tie",
        "winner": winner,
        "promotable": winner == "candidate" and deterministic_pass,
        "deterministicPass": deterministic_pass,
        "decisiveGaps": {"ab": ab["DECISIVE_GAP"], "ba": ba["DECISIVE_GAP"]},
        "evidence": {"ab": ab["EVIDENCE"], "ba": ba["EVIDENCE"]},
        "whatMustNotRegress": locks,
    }


def cmd_resolve(deck, requested_id: str | None, ab_path: str | None, ba_path: str | None) -> int:
    state = load_json(state_path(deck), default_state())
    rid = safe_id(requested_id or state.get("activeRun") or "")
    if not rid:
        raise ValueError("no active run")
    root = run_dir(deck, rid)
    run = load_json(root / "run.json")
    if not run or run.get("phase") != "prepared":
        raise ValueError(f"run {rid} is not prepared")
    ab_file = pathlib.Path(ab_path) if ab_path else root / "critic-packet" / "ab" / "response.json"
    ba_file = pathlib.Path(ba_path) if ba_path else root / "critic-packet" / "ba" / "response.json"
    mapping = load_json(root / "mapping.json")
    result = resolve_pair(load_json(ab_file), load_json(ba_file), mapping, run["deterministicPass"])
    result["runId"] = rid
    result["performanceSeconds"] = {
        "champion": run.get("champion", {}).get("timingsSeconds", {}),
        "candidate": run.get("candidate", {}).get("timingsSeconds", {}),
    }
    atomic_json(root / "result.json", result)
    run.update({"phase": "resolved", "result": str((root / "result.json").resolve())})
    atomic_json(root / "run.json", run)
    state["activeRun"] = rid
    state["updatedAt"] = now()
    atomic_json(state_path(deck), state)
    trace(deck, "run.resolve", runId=rid, winner=result["winner"],
          orderInvariant=result["orderInvariant"], promotable=result["promotable"])
    print(json.dumps(result, indent=2))
    return 0 if result["orderInvariant"] else 2


def cmd_promote(deck, requested_id: str | None) -> int:
    state = load_json(state_path(deck), default_state())
    rid = safe_id(requested_id or state.get("activeRun") or "")
    root = run_dir(deck, rid)
    run = load_json(root / "run.json")
    result = load_json(root / "result.json")
    if not run or not result:
        raise ValueError("resolve the run before promotion")
    if not result.get("promotable"):
        print(f"NOT PROMOTED: winner={result.get('winner')}; the best-known champion is unchanged.")
        return 2
    current_hash, _ = tree_manifest(deck.dir)
    candidate = run["candidate"]
    if current_hash != candidate["sourceHash"]:
        raise ValueError("working deck changed after capture; prepare a fresh comparison")
    state["champion"] = candidate
    state["qualified"] = True
    locks = list(state.get("whatMustNotRegress", []))
    for item in result.get("whatMustNotRegress", []):
        if item not in locks:
            locks.append(item)
    state["whatMustNotRegress"] = locks
    state["activeRun"] = None
    state["cycleIterations"] = 0
    state["updatedAt"] = now()
    result["promoted"] = True
    result["promotedAt"] = now()
    atomic_json(root / "result.json", result)
    run["phase"] = "promoted"
    atomic_json(root / "run.json", run)
    atomic_json(state_path(deck), state)
    trace(deck, "champion.promote", runId=rid, sourceHash=candidate["sourceHash"],
          regressionLocks=locks)
    print(f"PROMOTED {candidate['sourceHash']}\n  regression locks: {len(locks)}")
    return 0


def cmd_edge_update(deck, reason: str) -> int:
    """Advance source-only delivery metadata when the rendered artifact is exact.

    This is intentionally narrower than promotion: a qualified champion must
    already exist, the new capture must clear every deterministic gate, and its
    render hash must be byte-identical to the champion. It is for font maps,
    export metadata, and other deterministic edges, never slide content.
    """
    state = load_json(state_path(deck), default_state())
    champion = state.get("champion")
    if not state.get("qualified") or not champion:
        raise ValueError("edge update requires an already qualified champion")
    current_hash, _ = tree_manifest(deck.dir)
    if current_hash == champion.get("sourceHash"):
        print("STOP: source already matches the champion")
        return 2
    rid = "edge-" + new_run_id(current_hash)
    root = run_dir(deck, rid)
    manifest = capture(deck, root / "candidate")
    if not all(manifest["gates"].values()):
        raise RuntimeError("edge update failed a deterministic gate")
    if manifest["renderHash"] != champion.get("renderHash"):
        raise ValueError("rendered artifact changed; use a blind critic comparison")
    candidate = snapshot_summary(manifest, root / "candidate")
    record = {
        "schemaVersion": "1.0",
        "runId": rid,
        "phase": "edge-promoted",
        "createdAt": now(),
        "reason": reason,
        "previousChampion": champion,
        "candidate": candidate,
        "renderByteIdentical": True,
        "deterministicPass": True,
        "whatMustNotRegress": state.get("whatMustNotRegress", []),
    }
    atomic_json(root / "run.json", record)
    atomic_json(root / "result.json", {
        "schemaVersion": "1.0",
        "runId": rid,
        "winner": "candidate",
        "promotionMode": "deterministic-edge",
        "reason": reason,
        "renderByteIdentical": True,
        "promoted": True,
        "promotedAt": now(),
    })
    state["champion"] = candidate
    state["activeRun"] = None
    state["updatedAt"] = now()
    atomic_json(state_path(deck), state)
    trace(deck, "champion.edge_update", runId=rid, reason=reason,
          sourceHash=candidate["sourceHash"], renderHash=candidate["renderHash"])
    print(f"EDGE PROMOTED {candidate['sourceHash']}\n  render byte-identical to the qualified champion")
    return 0


def verify_state(deck) -> tuple[bool, list[str]]:
    cfg = improvement_config(deck)
    if not cfg.get("required"):
        return True, ["improvement gate is not required"]
    state = load_json(state_path(deck), default_state())
    messages = []
    if not quality_bars(deck):
        messages.append("no quality bars declared")
    if not state.get("qualified"):
        messages.append("no challenger has won an order-invariant artifact comparison")
    if not state.get("champion"):
        messages.append("no champion exists")
    else:
        current_hash, _ = tree_manifest(deck.dir)
        if current_hash != state["champion"].get("sourceHash"):
            messages.append("working source is not the promoted champion")
    if state.get("activeRun"):
        active = load_json(run_dir(deck, state["activeRun"]) / "run.json", {})
        if active.get("phase") in ("started", "prepared"):
            messages.append(f"run {state['activeRun']} is still {active.get('phase')}")
    return not messages, messages or ["promoted champion matches the working artifact"]


def cmd_verify(deck) -> int:
    ok, messages = verify_state(deck)
    print(("PASS" if ok else "FAIL") + " improvement gate")
    for message in messages:
        print("  " + message)
    return 0 if ok else 2


def cmd_status(deck) -> int:
    state = load_json(state_path(deck), default_state())
    ok, messages = verify_state(deck)
    print(json.dumps({
        "deck": deck.rel,
        "required": bool(improvement_config(deck).get("required")),
        "qualityBars": [bar.get("id") for bar in quality_bars(deck)],
        "champion": state.get("champion"),
        "qualified": state.get("qualified"),
        "activeRun": state.get("activeRun"),
        "cycleIterations": state.get("cycleIterations"),
        "whatMustNotRegress": state.get("whatMustNotRegress", []),
        "verification": {"ok": ok, "messages": messages},
        "trace": str(trace_path(deck)),
    }, indent=2))
    return 0


def cmd_note(deck, stage: str, message: str, requested_id: str | None) -> int:
    state = load_json(state_path(deck), default_state())
    rid = requested_id or state.get("activeRun")
    trace(deck, "agent.note", runId=rid, stage=stage, message=message)
    print(f"recorded {stage}" + (f" for {rid}" if rid else ""))
    return 0


def image_preview(original: pathlib.Path, preview: pathlib.Path, crop: str | None) -> dict:
    from PIL import Image
    with Image.open(original) as image:
        source_size = list(image.size)
        if crop:
            values = [int(value.strip()) for value in crop.split(",")]
            if len(values) != 4:
                raise ValueError("crop must be x,y,width,height")
            x, y, width, height = values
            image = image.crop((x, y, x + width, y + height))
        image.convert("RGB").save(preview, "PNG")
        return {"sourceDimensions": source_size, "previewDimensions": list(image.size)}


def pdf_preview(original: pathlib.Path, preview: pathlib.Path, page: int) -> dict:
    import pymupdf
    document = pymupdf.open(original)
    if page < 1 or page > len(document):
        raise ValueError(f"page must be 1..{len(document)}")
    pixmap = document[page - 1].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
    pixmap.save(preview)
    return {"pages": len(document), "previewPage": page,
            "previewDimensions": [pixmap.width, pixmap.height]}


def pptx_decompile(original: pathlib.Path, target: pathlib.Path) -> dict:
    media = []
    slide_count = 0
    with zipfile.ZipFile(original) as archive:
        for info in archive.infolist():
            if re.fullmatch(r"ppt/slides/slide\d+\.xml", info.filename):
                slide_count += 1
            if info.filename.startswith("ppt/media/") and not info.is_dir():
                body = archive.read(info.filename)
                name = pathlib.Path(info.filename).name
                dst = target / "decompiled" / "media" / name
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(body)
                media.append({"path": str(dst.relative_to(target)), "sha256": sha256_bytes(body), "bytes": len(body)})
    return {"slides": slide_count, "decompiledMedia": media}


def cmd_reference(deck, artifact: str, bar_id: str, quality: str, scopes: list[str],
                  page: int, crop: str | None, allowed_use: str) -> int:
    source = pathlib.Path(artifact).expanduser().resolve()
    if not source.is_file():
        raise ValueError(f"reference does not exist: {source}")
    ident = safe_id(bar_id)
    target = deck.dir / "references" / ident
    if target.exists():
        raise ValueError(f"reference id already exists: {ident}")
    target.mkdir(parents=True)
    original = target / ("original" + source.suffix.lower())
    shutil.copy2(source, original)
    metadata = {}
    preview = target / "preview.png"
    suffix = source.suffix.lower()
    if suffix in (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"):
        metadata = image_preview(original, preview, crop)
    elif suffix == ".pdf":
        metadata = pdf_preview(original, preview, page)
    elif suffix == ".pptx":
        metadata = pptx_decompile(original, target)
    else:
        preview = None
    manifest = {
        "schemaVersion": "1.0",
        "id": ident,
        "quality": quality,
        "scope": scopes or ["deck"],
        "allowedUse": allowed_use,
        "ingestedAt": now(),
        "original": original.name,
        "originalName": source.name,
        "originalSha256": sha256_file(original),
        "byteForBytePreserved": original.read_bytes() == source.read_bytes(),
        "preview": preview.name if preview else None,
        **metadata,
    }
    atomic_json(target / "reference.json", manifest)

    config_path = deck.dir / "deck.json"
    config = load_json(config_path, {})
    bars = list(config.get("quality_bars") or [])
    if any(item.get("id") == ident for item in bars):
        raise ValueError(f"deck.json already declares quality bar {ident}")
    relative = (preview or original).relative_to(deck.dir).as_posix()
    bars.append({"id": ident, "artifact": relative, "quality": quality, "scope": scopes or ["deck"]})
    config["quality_bars"] = bars
    atomic_json(config_path, config)
    trace(deck, "reference.ingest", id=ident, sourceHash=manifest["originalSha256"],
          byteForBytePreserved=manifest["byteForBytePreserved"])
    print(f"{ident}\n  original {original}\n  bar {relative}\n  sha256 {manifest['originalSha256']}")
    return 0


def load_rows(path: pathlib.Path) -> list[dict]:
    if path.suffix.lower() == ".jsonl":
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    value = json.loads(path.read_text())
    return value if isinstance(value, list) else value.get("labels", [])


def cmd_calibrate(labels: str) -> int:
    rows = load_rows(pathlib.Path(labels))
    ref_second, ref_first = [], []
    for row in rows:
        reference = row.get("reference", "candidate")
        ab, ba = str(row["ab"]).upper(), str(row["ba"]).upper()
        if ab not in ("A", "B") or ba not in ("A", "B"):
            continue
        if reference == "candidate":
            ref_second.append(ab)
            ref_first.append(ba)
        elif reference == "champion":
            ref_second.append(ba)
            ref_first.append(ab)
        else:
            raise ValueError("reference must be candidate or champion")
    report = preference.balanced(ref_second, ref_first)
    print(json.dumps(report, indent=2))
    return 0 if report["may_gate"] else 2


def cmd_ablate(deck, excluded: list[str], cases: list[str]) -> int:
    spec = load_json(GROUPS, {})
    known = {group["id"]: group for group in spec.get("groups", [])}
    unknown = [item for item in excluded if item not in known]
    if unknown:
        raise ValueError("unknown instruction group(s): " + ", ".join(unknown))
    forbidden = [item for item in excluded if known[item].get("tier") == "edge"]
    if forbidden:
        raise ValueError("deterministic edge groups are not ablated: " + ", ".join(forbidden))
    payload = {
        "schemaVersion": "1.0",
        "createdAt": now(),
        "deck": deck.rel,
        "excludedGroups": excluded,
        "representativeCases": cases,
        "method": [
            "Build the same cases once with the full guidance and once without only these groups.",
            "Use the normal artifact capture and swapped-order critic packets.",
            "Retain the smaller instruction set only when it wins without violating deterministic gates.",
        ],
        "groups": [known[item] for item in excluded],
    }
    digest = sha256_bytes(json.dumps(payload, sort_keys=True).encode()).split(":")[-1][:12]
    target = work_root(deck) / "ablations" / digest / "experiment.json"
    atomic_json(target, payload)
    trace(deck, "instructions.ablation", experiment=digest, excluded=excluded, cases=cases)
    print(target)
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="slides improve", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="action", required=True)

    def deck_arg(command):
        command.add_argument("deck", nargs="?", help="deck fragment; defaults to deck in cwd")
        return command

    command = deck_arg(sub.add_parser("start", help="freeze the best-known artifact and open a run"))
    command.add_argument("--run-id")
    command.add_argument("--new-cycle", action="store_true",
                         help="reset the iteration stop after changing the goal, bars, or approach")
    command = deck_arg(sub.add_parser("prepare", help="capture the challenger and make blind AB/BA packets"))
    command.add_argument("--run-id")
    command = deck_arg(sub.add_parser("resolve", help="validate and resolve two swapped-order critic responses"))
    command.add_argument("--run-id")
    command.add_argument("--ab", help="AB response JSON (default packet/ab/response.json)")
    command.add_argument("--ba", help="BA response JSON (default packet/ba/response.json)")
    command = deck_arg(sub.add_parser("promote", help="retain the challenger only after a clean pairwise win"))
    command.add_argument("--run-id")
    command = deck_arg(sub.add_parser("edge-update", help="promote source-only delivery metadata when renders are identical"))
    command.add_argument("--reason", required=True)
    deck_arg(sub.add_parser("verify", help="gate finalization on the promoted champion"))
    deck_arg(sub.add_parser("status", help="show champion, run, bars, locks, and verification"))
    command = deck_arg(sub.add_parser("note", help="trace the builder's chosen approach or change"))
    command.add_argument("--stage", required=True,
                         choices=["approach", "change", "observation", "decision"])
    command.add_argument("--message", required=True)
    command.add_argument("--run-id")

    command = deck_arg(sub.add_parser("reference", help="preserve and decompile a compositional quality bar"))
    command.add_argument("artifact")
    command.add_argument("--id", required=True)
    command.add_argument("--quality", required=True)
    command.add_argument("--scope", action="append", default=[])
    command.add_argument("--page", type=int, default=1)
    command.add_argument("--crop", help="image crop x,y,width,height")
    command.add_argument("--allowed-use", default="comparison only")

    command = sub.add_parser("calibrate", help="measure order invariance and balanced agreement")
    command.add_argument("labels", help="JSON/JSONL rows with reference, ab and ba")
    command = deck_arg(sub.add_parser("ablate", help="create a one-group-at-a-time instruction experiment"))
    command.add_argument("--without", action="append", required=True)
    command.add_argument("--case", action="append", default=[])

    args = parser.parse_args(argv)
    if args.action == "calibrate":
        return cmd_calibrate(args.labels)

    import slides as cli
    deck = cli.resolve_deck(args.deck)
    if args.action == "start":
        return cmd_start(deck, args.run_id, args.new_cycle)
    if args.action == "prepare":
        return cmd_prepare(deck, args.run_id)
    if args.action == "resolve":
        return cmd_resolve(deck, args.run_id, args.ab, args.ba)
    if args.action == "promote":
        return cmd_promote(deck, args.run_id)
    if args.action == "edge-update":
        return cmd_edge_update(deck, args.reason)
    if args.action == "verify":
        return cmd_verify(deck)
    if args.action == "status":
        return cmd_status(deck)
    if args.action == "note":
        return cmd_note(deck, args.stage, args.message, args.run_id)
    if args.action == "reference":
        return cmd_reference(deck, args.artifact, args.id, args.quality, args.scope,
                             args.page, args.crop, args.allowed_use)
    if args.action == "ablate":
        return cmd_ablate(deck, args.without, args.case)
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, RuntimeError, OSError, json.JSONDecodeError) as error:
        print(f"improve: {error}", file=sys.stderr)
        raise SystemExit(2)
