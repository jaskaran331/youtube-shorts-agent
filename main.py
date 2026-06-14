"""
⚽ YouTube Shorts Football Agent — Main Orchestrator
=====================================================
Orchestrates the full pipeline: research → script → voiceover → clips → assemble → upload → distribute → log

Usage:
    python main.py                          # Full pipeline
    python main.py --dry-run                # Everything except upload
    python main.py --topic "Custom topic"   # Override trend research
    python main.py --step research          # Run only one step
"""

import argparse
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

# Ensure project root is in path
sys.path.insert(0, str(Path(__file__).parent))

from config import Config
from modules.trend_researcher import TrendResearcher
from modules.script_writer import ScriptWriter
from modules.video_generator import VideoGenerator
from modules.clip_fetcher import MusicFetcher
from modules.video_assembler import VideoAssembler
from modules.metadata_generator import MetadataGenerator
from modules.youtube_uploader import YouTubeUploader
from modules.distributor import Distributor
from modules.sheet_logger import SheetLogger

# ─── Logging Setup ───────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(levelname)-8s │ %(name)-20s │ %(message)s",
    datefmt="%H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(Config.OUTPUT_DIR / "agent.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("main")


# ─── Pipeline Steps ──────────────────────────────────────────────────────────

def step_research(custom_topic: str = None) -> dict:
    """STEP 1: Research trending football topics and pick the best one."""
    logger.info("=" * 60)
    logger.info("🔍 STEP 1 — Trend Research")
    logger.info("=" * 60)

    if custom_topic:
        logger.info(f"Using custom topic: {custom_topic}")
        return {
            "topic": custom_topic,
            "score": 10.0,
            "context": f"Research real facts about: {custom_topic}",
            "key_facts": [],  # Let Gemini research the actual facts
            "hashtags": ["#football", "#soccer", "#WorldCup2026", "#shorts"],
        }

    researcher = TrendResearcher()
    topics = researcher.research_trends()

    if not topics:
        raise ValueError("TrendResearcher returned no topics, and fallback failed.")

    best = topics[0]
    logger.info(f"✅ Best topic: {best['topic']} (score: {best['score']:.1f})")
    return best


def step_script(topic_data: dict) -> dict:
    """STEP 2: Generate a viral Short script from the topic."""
    logger.info("=" * 60)
    logger.info("📝 STEP 2 — Script Writing")
    logger.info("=" * 60)

    writer = ScriptWriter()
    script = writer.generate_script(topic_data)

    logger.info(f"✅ Script generated ({len(script.get('scenes', []))} scenes)")
    if script.get("scenes"):
        logger.info(f"   Scene 1: {script['scenes'][0][:80]}...")

    return script


def step_video_generation(script: dict) -> list[str]:
    """STEP 3: Generate visual scenes using Pollinations AI."""
    logger.info("=" * 60)
    logger.info("🖼️  STEP 3 — Video Generation (Images)")
    logger.info("=" * 60)

    generator = VideoGenerator(temp_dir=str(Config.TEMP_DIR))
    images = generator.generate_scenes(script)

    logger.info(f"✅ Generated {len(images)} scenes.")
    return images


def step_music(topic_data: dict) -> str:
    """STEP 4: Fetch trending background music."""
    logger.info("=" * 60)
    logger.info("🎵 STEP 4 — Music Fetching")
    logger.info("=" * 60)

    fetcher = MusicFetcher()
    music_path = fetcher.fetch_music(f"{topic_data['topic']} funny background music trending")

    logger.info(f"✅ Fetched music: {music_path}")
    return music_path


def step_assemble(images: list[str], music_path: str) -> tuple[str, float]:
    """STEP 5: Assemble the final animated Short video."""
    logger.info("=" * 60)
    logger.info("🎥 STEP 5 — Video Assembly")
    logger.info("=" * 60)

    assembler = VideoAssembler()

    start = time.time()
    video_path = assembler.assemble(images, music_path)
    render_time = time.time() - start

    logger.info(f"✅ Video assembled in {render_time:.1f}s")
    logger.info(f"   Output: {video_path}")

    return video_path, render_time


def step_metadata(topic_data: dict, script: dict) -> dict:
    """STEP 6: Generate algorithm-optimized metadata."""
    logger.info("=" * 60)
    logger.info("📊 STEP 6 — Metadata Optimization")
    logger.info("=" * 60)

    generator = MetadataGenerator()
    metadata = generator.generate(topic_data, script)

    logger.info(f"✅ Metadata generated")
    logger.info(f"   Title: {metadata['title']}")
    logger.info(f"   Tags: {len(metadata['tags'])} tags")
    logger.info(f"   Hashtags: {', '.join(metadata['hashtags'][:5])}")

    # Save metadata to file
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    meta_path = Config.OUTPUT_DIR / f"metadata_{timestamp}.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)
    logger.info(f"   Saved to: {meta_path}")

    return metadata


def step_upload(video_path: str, metadata: dict, dry_run: bool = False) -> dict:
    """STEP 7: Upload to YouTube."""
    logger.info("=" * 60)
    logger.info("⬆️  STEP 7 — YouTube Upload")
    logger.info("=" * 60)

    if dry_run:
        logger.info("🏃 DRY RUN — Skipping upload")
        return {
            "video_id": "DRY_RUN",
            "url": "https://youtube.com/shorts/DRY_RUN",
            "status": "dry_run",
        }

    try:
        uploader = YouTubeUploader()
        uploader.authenticate()
        result = uploader.upload(video_path, metadata)

        logger.info(f"✅ Uploaded successfully!")
        logger.info(f"   URL: {result['url']}")
        logger.info(f"   Video ID: {result['video_id']}")

        # Add to playlist
        try:
            uploader.add_to_playlist(result["video_id"])
            logger.info("   Added to 'Daily Brain Rot Shorts' playlist")
        except Exception as e:
            logger.warning(f"   Failed to add to playlist: {e}")

        return result
    except Exception as e:
        logger.error(f"❌ Upload failed: {e}")
        return {"video_id": None, "url": None, "status": f"failed: {e}"}


def step_distribute(upload_result: dict, metadata: dict, topic_data: dict, dry_run: bool = False) -> dict:
    """STEP 8: Distribute to Reddit and Telegram."""
    logger.info("=" * 60)
    logger.info("📢 STEP 8 — Distribution")
    logger.info("=" * 60)

    if dry_run or not upload_result.get("url"):
        logger.info("🏃 DRY RUN — Skipping distribution")
        return {"reddit_posts": [], "telegram_sent": False}

    try:
        distributor = Distributor()
        result = distributor.distribute(
            video_url=upload_result["url"],
            title=metadata["title"],
            topic=topic_data["topic"],
        )

        logger.info(f"✅ Distribution complete")
        logger.info(f"   Reddit posts: {len(result.get('reddit_posts', []))}")
        logger.info(f"   Telegram: {'✅' if result.get('telegram_sent') else '❌'}")

        return result
    except Exception as e:
        logger.warning(f"⚠️  Distribution failed: {e}")
        return {"reddit_posts": [], "telegram_sent": False}


def step_log(run_data: dict, dry_run: bool = False):
    """STEP 9: Log everything to Google Sheets / CSV."""
    logger.info("=" * 60)
    logger.info("📋 STEP 9 — Logging")
    logger.info("=" * 60)

    try:
        sheet_logger = SheetLogger()
        sheet_logger.log_upload(run_data)
        logger.info("✅ Logged to spreadsheet/CSV")
    except Exception as e:
        logger.warning(f"⚠️  Logging failed: {e}")

        # Fallback: log to local JSON
        log_path = Config.OUTPUT_DIR / "runs.jsonl"
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(run_data, ensure_ascii=False) + "\n")
        logger.info(f"   Fallback logged to: {log_path}")


# ─── Main Pipeline ────────────────────────────────────────────────────────────

def run_pipeline(args):
    """Execute the full YouTube Shorts pipeline."""
    pipeline_start = time.time()
    today = datetime.now().strftime("%Y-%m-%d")

    logger.info("🚀" * 20)
    logger.info("⚽ YOUTUBE SHORTS FOOTBALL AGENT")
    logger.info(f"📅 Date: {today}")
    logger.info(f"🏃 Mode: {'DRY RUN' if args.dry_run else 'FULL PIPELINE'}")
    logger.info("🚀" * 20)

    # Validate config
    Config.validate()
    Config.info()

    # ── Step 1: Research ──
    topic_data = step_research(custom_topic=args.topic)

    if args.step == "research":
        print(json.dumps(topic_data, indent=2, ensure_ascii=False))
        return

    # ── Step 2: Script ──
    script = step_script(topic_data)

    if args.step == "script":
        print(json.dumps(script, indent=2, ensure_ascii=False))
        return

    # ── Step 3: Video Generation ──
    images = step_video_generation(script)

    if args.step == "voiceover":
        print(json.dumps(images, indent=2, ensure_ascii=False))
        return

    # ── Step 4: Music ──
    music_path = step_music(topic_data)

    if args.step == "clips":
        print(f"Music fetched: {music_path}")
        return

    # ── Step 5: Assemble ──
    video_path, render_time = step_assemble(images, music_path)

    if args.step == "assemble":
        print(f"Video rendered: {video_path}")
        return

    # ── Step 6: Metadata ──
    metadata = step_metadata(topic_data, script)

    # ── Step 7: Upload ──
    upload_result = step_upload(video_path, metadata, dry_run=args.dry_run)

    # ── Step 8: Distribute ──
    dist_result = step_distribute(upload_result, metadata, topic_data, dry_run=args.dry_run)

    # ── Step 9: Log ──
    pipeline_time = time.time() - pipeline_start
    run_data = {
        "date": today,
        "topic": topic_data["topic"],
        "title": metadata["title"],
        "youtube_url": upload_result.get("url", ""),
        "video_id": upload_result.get("video_id", ""),
        "views_at_1hr": 0,
        "status": upload_result.get("status", "unknown"),
        "reddit_posts": dist_result.get("reddit_posts", []),
        "render_time_seconds": round(render_time, 1),
        "total_pipeline_seconds": round(pipeline_time, 1),
        "video_path": video_path,
    }

    step_log(run_data, dry_run=args.dry_run)

    # ── Final Output ──
    logger.info("=" * 60)
    logger.info("🏁 PIPELINE COMPLETE")
    logger.info("=" * 60)

    output_json = {
        "date": run_data["date"],
        "topic": run_data["topic"],
        "title": run_data["title"],
        "youtube_url": run_data["youtube_url"],
        "views_at_1hr": run_data["views_at_1hr"],
        "status": run_data["status"],
    }

    print("\n" + "=" * 60)
    print("📊 RUN REPORT")
    print("=" * 60)
    print(json.dumps(output_json, indent=2, ensure_ascii=False))
    print("=" * 60)
    print(f"⏱️  Total time: {pipeline_time:.1f}s")
    print(f"🎥 Video: {video_path}")
    print("=" * 60)

    return output_json


# ─── CLI ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="⚽ YouTube Shorts Football Agent — Automated viral football Shorts pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                              # Full pipeline
  python main.py --dry-run                    # Everything except upload
  python main.py --topic "World Cup 2026"     # Custom topic
  python main.py --step research              # Run only trend research
  python main.py --step script                # Run research + script only
        """,
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run the full pipeline but skip YouTube upload and distribution",
    )

    parser.add_argument(
        "--topic",
        type=str,
        default=None,
        help="Override trend research with a custom topic",
    )

    parser.add_argument(
        "--step",
        type=str,
        choices=["research", "script", "voiceover", "clips", "assemble"],
        default=None,
        help="Run pipeline up to a specific step and stop",
    )

    args = parser.parse_args()

    try:
        result = run_pipeline(args)
        sys.exit(0)
    except KeyboardInterrupt:
        logger.info("\n⛔ Pipeline interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"\n💥 Pipeline failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
