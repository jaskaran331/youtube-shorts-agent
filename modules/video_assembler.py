import logging
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from config import Config

logger = logging.getLogger(__name__)

class VideoAssembler:
    """Assembles a YouTube Short from images and background music using FFmpeg Ken Burns effect."""

    def __init__(self) -> None:
        self.output_dir: str = getattr(Config, "OUTPUT_DIR", os.path.join(".", "output"))
        self.temp_dir: str = getattr(Config, "TEMP_DIR", os.path.join(".", "temp"))
        os.makedirs(self.output_dir, exist_ok=True)
        os.makedirs(self.temp_dir, exist_ok=True)
        
        # 5 seconds per scene image
        self.scene_duration = 5.0
        
        logger.info("VideoAssembler ready.")

    def assemble(self, image_paths: list[str], music_path: str = None) -> str:
        """Assembles the final video."""
        run_id = uuid.uuid4().hex[:8]
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        output_file = os.path.join(self.output_dir, f"short_{timestamp}_{run_id}.mp4")
        
        if not image_paths:
            raise ValueError("No images provided to assemble.")
            
        logger.info(f"Assembling {len(image_paths)} images into video...")
        
        # Step 1: Create a concat file and filter graph for the images
        # We will apply a simple zoompan (Ken Burns) to each image
        concat_file = os.path.join(self.temp_dir, f"concat_{run_id}.txt")
        processed_videos = []
        
        for i, img in enumerate(image_paths):
            out_vid = os.path.join(self.temp_dir, f"scene_{run_id}_{i}.mp4")
            # Convert Windows path backslashes if needed, but ffmpeg usually handles them if we don't complex-filter it too hard.
            # Zoompan filter: scale to 1080x1920 (crop/pad), then zoom in slowly
            
            # Simple zoompan: Zoom from 1.0 to 1.15 over the duration.
            # We scale the image to aspect ratio 9:16 first, crop, then zoompan.
            
            filter_str = (
                "scale=1080:1920:force_original_aspect_ratio=increase,"
                "crop=1080:1920,"
                "zoompan=z='min(zoom+0.0015,1.15)':d=125:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920"
            )
            
            cmd = [
                "ffmpeg", "-y",
                "-loop", "1",
                "-i", img,
                "-vf", filter_str,
                "-c:v", "libx264",
                "-t", str(self.scene_duration),
                "-pix_fmt", "yuv420p",
                "-crf", "18",
                "-preset", "fast",
                out_vid
            ]
            
            subprocess.run(cmd, check=True, capture_output=True)
            processed_videos.append(out_vid)
            
        # Write concat file
        with open(concat_file, "w", encoding="utf-8") as f:
            for vid in processed_videos:
                # ffmpeg requires forward slashes
                vid_fwd = vid.replace("\\", "/")
                f.write(f"file '{vid_fwd}'\n")
                
        # Step 2: Concatenate videos and add music
        total_duration = len(image_paths) * self.scene_duration
        
        if music_path:
            logger.info("Mixing background music...")
            cmd_final = [
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0",
                "-i", concat_file,
                "-stream_loop", "-1", "-i", music_path, # Loop music infinitely
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k",
                "-shortest", # End when the shortest stream ends (the video)
                "-t", str(total_duration), # Explicitly cut at video duration
                output_file
            ]
        else:
            logger.info("No music provided, generating silent video...")
            cmd_final = [
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0",
                "-i", concat_file,
                "-c", "copy",
                output_file
            ]
            
        logger.info(f"Rendering final video: {output_file}")
        subprocess.run(cmd_final, check=True, capture_output=True)
        
        return output_file
