from __future__ import annotations

import re
import sys
import threading
from contextlib import redirect_stdout
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT / "battle_cats_scanner"
DATA = PROJECT / "data"
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from core.banner_loader import load_all_banners
from core.cat_database import CATS
from core.scanner import SeedScanner

app = FastAPI(title="BC Seed Scanner", version="1.0.0")
MAX_SEEDS = 0x100000000
MAX_ROLLS = 200
SCAN_LOCK = threading.Lock()
JOB_EXECUTOR = ThreadPoolExecutor(max_workers=1)
JOBS = {}
JOBS_LOCK = threading.Lock()
STATIC = ROOT / "static"


def get_banners():
    try:
        return [
            banner for banner in load_all_banners(DATA)
            if getattr(banner, "_banner_source", "") == "godfat"
            and banner.pool.rates_configured
        ]
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Banner data could not be loaded: {exc}") from exc


def cat_json(cat_id: int):
    rarity = CATS.rarity(cat_id)
    labels = {1: "EX", 2: "Rare", 3: "Super Rare", 4: "Uber Rare", 5: "Legend Rare"}
    return {"id": cat_id, "name": CATS.display_name(cat_id), "rarity": labels.get(rarity, "Unknown")}


def result_json(result):
    rarity_names = {2: "Rare", 3: "Super Rare", 4: "Uber Rare", 5: "Legend Rare"}
    rolls = []
    for index, roll in enumerate(result.rolls or [], start=1):
        rolls.append({
            "number": index,
            "cat_id": roll.id,
            "cat": CATS.display_name(roll.id),
            "rarity": rarity_names.get(roll.rarity, "Unknown"),
            "rarity_id": roll.rarity,
            "track": "B" if roll.track else "A",
            "guaranteed": roll.guaranteed,
            "switched": roll.switched,
        })
    return {
        "seed": result.seed,
        "ubers": result.ubers,
        "legends": result.legends,
        "best11": result.best11,
        "best11_start": result.best11_start,
        "longest_streak": result.longest_streak,
        "first_uber": result.first_uber if result.first_uber <= (result.roll_count or 0) else None,
        "rolls": rolls,
        "score": result.score()[0],
    }


class ScanRequest(BaseModel):
    banner_index: int = Field(ge=0)
    start_seed: int = Field(default=0, ge=0, le=4_294_967_295)
    number_of_seeds: int = Field(default=1000, ge=1, le=MAX_SEEDS)
    rolls: int = Field(default=50, ge=1, le=MAX_ROLLS)
    keep_best: int = Field(default=25, ge=1, le=100)
    guaranteed_11: Optional[bool] = None
    track_switching: bool = True
    cat_query: Optional[str] = Field(default=None, max_length=100)
    within_rolls: Optional[int] = Field(default=None, ge=1)
    min_ubers: Optional[int] = Field(default=None, ge=0)
    min_best11: Optional[int] = Field(default=None, ge=0)


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/banners")
def banners():
    items = get_banners()
    return {
        "banners": [
            {
                "index": index,
                "name": banner.display_name,
                "guaranteed_11": bool(getattr(banner, "_godfat_guaranteed", False)),
                "rates": {
                    "rare": banner.pool.rare / 100,
                    "super": banner.pool.super / 100,
                    "uber": banner.pool.uber / 100,
                    "legend": banner.pool.legend / 100,
                },
                "cats": {
                    "rare": len(banner.pool.get_slots(2)),
                    "super": len(banner.pool.get_slots(3)),
                    "uber": len(banner.pool.get_slots(4)),
                    "legend": len(banner.pool.get_slots(5)),
                },
            }
            for index, banner in enumerate(items)
        ],
        "source": "Godfat banner snapshot",
    }


@app.get("/api/cats")
def search_cats(q: str = "", limit: int = 20):
    if not q.strip():
        return {"cats": []}
    if q.strip().isdecimal():
        cat_id = int(q.strip())
        return {"cats": [cat_json(cat_id)] if cat_id in CATS else []}
    matches = CATS.search(q)[:max(1, min(limit, 50))]
    return {"cats": [cat_json(cat_id) for cat_id, _ in matches]}


class ScanProgressWriter:
    """Forward the original scanner's terminal progress line into the web job."""
    pattern = re.compile(r"\\]\\s*[\\d.]+%\\s+([\\d,]+)/([\\d,]+)\\s+([\\d,]+)\\s+seeds/s\\s+ETA\\s+([\\d.]+)s")

    def __init__(self, job_id, started, target):
        self.job_id = job_id
        self.started = started
        self.target = target
        self.buffer = ""

    def write(self, value):
        self.target.write(value)
        self.buffer += value
        parts = re.split(r"[\\r\\n]", self.buffer)
        self.buffer = parts.pop()
        for line in parts:
            match = self.pattern.search(line)
            if match:
                scanned, total, speed, _eta = match.groups()
                elapsed = time.perf_counter() - self.started
                with JOBS_LOCK:
                    job = JOBS.get(self.job_id)
                    if job and job.get("status") == "running":
                        job.update(scanned=int(scanned.replace(",", "")),
                                   total=int(total.replace(",", "")),
                                   elapsed_seconds=elapsed,
                                   seeds_per_second=int(speed.replace(",", "")))

    def flush(self):
        self.target.flush()


def run_scan_job(job_id, request, banner, ids, guaranteed):
    started = time.perf_counter()
    with JOBS_LOCK:
        JOBS[job_id].update(status="running", scanned=0, total=request.number_of_seeds, elapsed_seconds=0, seeds_per_second=0)
    try:
        scanner = SeedScanner(pool=banner.pool, rolls=request.rolls, keep_best=request.keep_best,
                              guaranteed_11=guaranteed, track_switching=request.track_switching,
                              banner_name=banner.display_name)
        progress_writer = ScanProgressWriter(job_id, started, sys.stdout)
        with redirect_stdout(progress_writer):
            scanner.scan(start_seed=request.start_seed, number_of_seeds=request.number_of_seeds,
                         ids=ids, within_rolls=request.within_rolls, min_ubers=request.min_ubers,
                         min_best11=request.min_best11, retain_all_results=False)
        has_filters = any(value is not None for value in (ids, request.min_ubers, request.min_best11))
        if has_filters:
            chosen = sorted(scanner.all_results, key=lambda item: item.score(), reverse=True)[:request.keep_best]
        else:
            chosen = [item[2] for item in sorted(scanner.best, key=lambda item: item[0], reverse=True)]
        elapsed = time.perf_counter() - started
        payload = {"banner": banner.display_name, "start_seed": request.start_seed,
                   "number_of_seeds": request.number_of_seeds, "rolls": request.rolls,
                   "guaranteed_11": guaranteed, "track_switching": request.track_switching,
                   "elapsed_seconds": round(elapsed, 3), "results": [result_json(item) for item in chosen],
                   "most_ubers": result_json(scanner.summary_results["ubers"][1]),
                   "matching_count": len(scanner.all_results) if has_filters else None}
        with JOBS_LOCK:
            JOBS[job_id].update(status="completed", scanned=request.number_of_seeds,
                                total=request.number_of_seeds, elapsed_seconds=elapsed,
                                seeds_per_second=request.number_of_seeds / elapsed if elapsed else 0,
                                result=payload)
    except Exception as exc:
        with JOBS_LOCK:
            JOBS[job_id].update(status="failed", error=f"Scan failed: {exc}",
                                elapsed_seconds=time.perf_counter() - started)


@app.post("/api/scan")
def scan(request: ScanRequest):
    if request.number_of_seeds + request.start_seed > 0x100000000:
        raise HTTPException(status_code=422, detail="The requested range exceeds the 32-bit seed space.")
    if request.within_rolls is not None and request.within_rolls > request.rolls:
        raise HTTPException(status_code=422, detail="Cat search roll limit cannot exceed rolls per seed.")
    if request.min_ubers is not None and request.min_ubers > request.rolls:
        raise HTTPException(status_code=422, detail="Minimum Uber count cannot exceed rolls per seed.")
    if request.min_best11 is not None and request.min_best11 > min(11, request.rolls):
        raise HTTPException(status_code=422, detail="Best 11-roll minimum is too high for this roll count.")
    available = get_banners()
    if request.banner_index >= len(available):
        raise HTTPException(status_code=404, detail="That banner is no longer available.")
    banner = available[request.banner_index]
    ids = None
    if request.cat_query and request.cat_query.strip():
        query = request.cat_query.strip()
        if query.isdecimal():
            cat_id = int(query)
            if cat_id not in CATS:
                raise HTTPException(status_code=404, detail=f"No cat with ID {cat_id} was found.")
        else:
            matches = CATS.search(query)
            if not matches:
                raise HTTPException(status_code=404, detail=f'No cat matched "{query}".')
            cat_id = matches[0][0]
        available_ids = {value for rarity in (2, 3, 4, 5) for value in banner.pool.get_slots(rarity)}
        if cat_id not in available_ids:
            raise HTTPException(status_code=422, detail="That cat is not in the selected banner pool.")
        ids = [cat_id]
    guaranteed = bool(getattr(banner, "_godfat_guaranteed", False)) if request.guaranteed_11 is None else request.guaranteed_11
    with JOBS_LOCK:
        job_id = uuid.uuid4().hex
        JOBS[job_id] = {"status": "queued", "scanned": 0, "total": request.number_of_seeds,
                        "elapsed_seconds": 0, "seeds_per_second": 0, "queued_at": time.time()}
    JOB_EXECUTOR.submit(run_scan_job, job_id, request, banner, ids, guaranteed)
    return {"job_id": job_id, "status": "queued", "queue_position": get_queue_position(job_id)}


def get_queue_position(job_id):
    """Return a 1-based position among waiting scans; running jobs are position 0."""
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job or job["status"] != "queued":
            return 0 if job and job["status"] == "running" else None
        waiting = sorted(
            (item_id for item_id, item in JOBS.items() if item["status"] == "queued"),
            key=lambda item_id: JOBS[item_id].get("queued_at", 0),
        )
        return waiting.index(job_id) + 1


@app.get("/api/scan/{job_id}")
def scan_status(job_id: str):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Scan job not found. It may have expired after a server restart.")
        response = {key: value for key, value in job.items() if key not in ("started_at", "queued_at")}
        if job["status"] == "queued":
            waiting = sorted(
                (item_id for item_id, item in JOBS.items() if item["status"] == "queued"),
                key=lambda item_id: JOBS[item_id].get("queued_at", 0),
            )
            response["queue_position"] = waiting.index(job_id) + 1
        elif job["status"] == "running":
            response["queue_position"] = 0
        else:
            response["queue_position"] = None
    return response

if STATIC.is_dir():
    app.mount("/", StaticFiles(directory=STATIC, html=True), name="website")
