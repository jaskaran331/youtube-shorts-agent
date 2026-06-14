# Automated YouTube Shorts Generator (Brain Rot Edition)

This is an automated Python pipeline that researches trending "Brain Rot" topics, generates AI scripts, fetches relevant images, assembles them into a high-energy short video with background music, and automatically uploads the result to YouTube.

## Features
- **Trend Research**: Scrapes the latest trends.
- **Script Writing**: Uses Google Gemini to write hyper-energetic, Gen-Alpha style meme scripts.
- **Image Generation**: Uses DuckDuckGo image search (with LoremFlickr fallback) to fetch chaotic images for scenes.
- **Music Fetching**: Uses `yt-dlp` to download royalty-free background music.
- **Video Assembly**: Uses `ffmpeg` to add zoom/pan effects, text overlays, and combine clips into a vertical 1080x1920 short.
- **Automated Uploading**: Uploads directly to YouTube using the YouTube Data API v3.

## Setup

1. **Install requirements**:
   ```bash
   pip install -r requirements.txt
   ```
2. **Install FFmpeg**: Ensure `ffmpeg` is installed and available in your system PATH.
3. **Environment Variables**: Create a `.env` file with the following keys:
   - `GEMINI_API_KEY`: Your Google Gemini API Key.
4. **YouTube Credentials**: 
   - Place your `client_secrets.json` from Google Cloud Console in the `credentials/` folder and run the `connect_youtube.py` script to generate an OAuth token.

## Usage

To run the pipeline and generate/upload a video:
```bash
python main.py
```
