import os
import logging
from flask import Flask, render_template, request, send_file, after_this_request
import yt_dlp
from flask import Response
import subprocess
import re


import subprocess
import sys

# Run once when server starts
try:
    # This uses the current Python interpreter to upgrade the package
    subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", "yt-dlp"], check=True)
    print("yt-dlp successfully updated via pip.")
except Exception as e:
    print("yt-dlp update failed:", e)

app = Flask(__name__)

# ------------------ CONFIG ------------------
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DOWNLOAD_FOLDER = 'temp_downloads'
os.makedirs(DOWNLOAD_FOLDER, exist_ok=True)


# ------------------ VIDEO INFO ------------------
def get_video_info(url):
    ydl_opts = {
    'quiet': True,
    'noplaylist': True,
    'geo_bypass': True,
    'nocheckcertificate': True,
    
    # The API strictly expects a dictionary: { "runtime_name": { "config_dict" } }
    'js_runtimes': {
        'node': {} 
    },
    
    'allow_untrusted_js': True,
    'remote_components': ['ejs:github'],
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

            video_details = {
                'title': info.get('title', 'Video'),
                'thumbnail': info.get('thumbnail'),
                'duration': format_duration(info.get('duration')),
                'channel': info.get('uploader', 'Unknown'),
                'url': url
            }

            v_links = {}

            # ✅ YouTube-specific clean resolution extraction
            for f in info.get('formats', []):
                if f.get('height') and f.get('vcodec') != 'none':
                    v_links[f.get('height')] = True

            # Sort resolutions high → low
            v_links = dict(sorted(v_links.items(), reverse=True))

            # Audio qualities
            a_links = {64: True, 128: True, 192: True, 256: True, 320: True}

            return video_details, v_links, a_links

    except Exception as e:
        logger.error(f"Metadata Fetch Error: {e}")
        return None, None, None


# ------------------ DOWNLOAD ------------------
@app.route('/download_file')
def download_file():
    url = request.args.get('url')
    file_type = request.args.get('type')
    quality = request.args.get('quality')

    if not url:
        return "Missing URL", 400

    out_tmpl = os.path.join(DOWNLOAD_FOLDER, '%(title).50s.%(ext)s')

    try:
        # Define the fix settings once
        js_fix = {
            'js_runtimes': {
                'node': {} 
            },
            'remote_components': ['ejs:github'],
            'allow_untrusted_js': True,
            'quiet': True
        }

        if file_type == "audio":
            ydl_opts = {
                **js_fix,  # Add the fix here
                'format': 'bestaudio/best',
                'outtmpl': out_tmpl,
                'postprocessors': [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': quality or '192',
                }],
            }
        else:
            ydl_opts = {
                **js_fix,  # Add the fix here
                'format': f'bestvideo[height<={quality}]+bestaudio/best',
                'outtmpl': out_tmpl,
                'merge_output_format': 'mp4',
            }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)

            base_filename = ydl.prepare_filename(info)
            base_no_ext = os.path.splitext(base_filename)[0]

            final_path = base_no_ext + (
                ".mp3" if file_type == "audio" else ".mp4"
            )

        if not os.path.exists(final_path):
            return "Download failed. Ensure FFmpeg is installed.", 500

        @after_this_request
        def cleanup(response):
            try:
                if os.path.exists(final_path):
                    os.remove(final_path)
            except Exception as e:
                logger.error(f"Cleanup error: {e}")
            return response

        return send_file(final_path, as_attachment=True)

    except Exception as e:
        logger.error(f"Download Error: {e}")
        return f"Download Failed: {str(e)}", 500

# ------------------ ROUTES ------------------
@app.route('/')
def index():
    return render_template('VD.html')


@app.route('/download', methods=['POST'])
def download_search():
    url = request.form.get('url')

    if not url:
        return "URL is required", 400

    video, v_links, a_links = get_video_info(url)

    if not video:
        return "Error: Could not fetch video data.", 500

    return render_template(
        'result.html',
        video=video,
        v_links=v_links,
        a_links=a_links
    )


# ------------------ UTIL ------------------
def format_duration(seconds):
    if not seconds:
        return "00:00"
    return f"{seconds//60}:{seconds%60:02d}"


# ------------------ RUN ------------------
if __name__ == '__main__':
    app.run(debug=True, port=5000, threaded=True)