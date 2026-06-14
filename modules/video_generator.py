import os
import time
import logging
import urllib.request
from pathlib import Path
from duckduckgo_search import DDGS

logger = logging.getLogger(__name__)

class VideoGenerator:
    """Generates scenes for the video by fetching images from DuckDuckGo."""

    def __init__(self, temp_dir: str):
        self.temp_dir = Path(temp_dir)
        self.temp_dir.mkdir(parents=True, exist_ok=True)

    def generate_scenes(self, script: dict) -> list[str]:
        """Fetch an image for each scene using DuckDuckGo Images."""
        scenes = script.get("scenes", [])
        if not scenes:
            raise ValueError("No scenes found in script.")

        generated_images = []
        
        with DDGS() as ddgs:
            for i, query in enumerate(scenes):
                logger.info(f"Fetching scene {i+1}/{len(scenes)}: {query[:50]}...")
                
                output_path = self.temp_dir / f"scene_{i:03d}.jpg"
                
                try:
                    # Search DDG Images
                    results = list(ddgs.images(
                        keywords=query,
                        region="wt-wt",
                        safesearch="off",
                        size="Large",
                        max_results=3
                    ))
                    
                    if not results:
                        logger.warning(f"No results for '{query}'. Trying fallback...")
                        results = list(ddgs.images(keywords="brain rot meme", max_results=1))
                        
                    if results:
                        image_url = results[0]["image"]
                        urllib.request.urlretrieve(image_url, str(output_path))
                        generated_images.append(str(output_path))
                        logger.info(f"✅ Scene {i+1} saved to {output_path.name} via DDG")
                    else:
                        raise ValueError("DDG returned no images")
                        
                except Exception as e:
                    logger.error(f"DDG failed for scene {i+1}: {e}. Using loremflickr fallback...")
                    # Fallback to loremflickr
                    fallback_url = f"https://loremflickr.com/1080/1920/meme,funny?random={i+1}"
                    try:
                        req = urllib.request.Request(fallback_url, headers={'User-Agent': 'Mozilla/5.0'})
                        with urllib.request.urlopen(req) as response:
                            with open(output_path, "wb") as f:
                                f.write(response.read())
                        generated_images.append(str(output_path))
                        logger.info(f"✅ Scene {i+1} saved to {output_path.name} via Fallback")
                    except Exception as fallback_err:
                        logger.error(f"Fallback failed too: {fallback_err}")
                
                time.sleep(2) # Respect rate limits

        return generated_images
