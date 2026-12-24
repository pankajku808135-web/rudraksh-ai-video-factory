import os
import re
import json
import time
import base64
import textwrap
from pathlib import Path

import requests
import edge_tts
import asyncio
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import (
    AudioFileClip, ImageClip, CompositeVideoClip,
    concatenate_videoclips
)

# ============================================================
# RUDRAKSH AI VIDEO FACTORY
# Creates Hindi story Shorts from Gemini-generated story,
# AI-generated still images, Hindi TTS, captions and YouTube upload.
# ============================================================

CONFIG = {
    "CHANNEL": "Rudraksh Thriller Stories",
    "LANGUAGE": "Hindi",
    # gemini-2.5-flash was retired/routed in Oct 2026.
    "TEXT_MODEL": os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite"),
    "IMAGE_MODEL": os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image"),
    "VOICE": os.getenv("EDGE_TTS_VOICE", "hi-IN-MadhurNeural"),
    "VIDEO_WIDTH": 1080,
    "VIDEO_HEIGHT": 1920,
    "TARGET_MIN_SECONDS": 30,
    "TARGET_MAX_SECONDS": 40,
    "MAX_PARTS": int(os.getenv("MAX_PARTS", "5")),
    "IMAGES_PER_PART": 3,
    "OUTPUT": "output",
    "FPS": 24,
}

API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
OUT = Path(CONFIG["OUTPUT"])
OUT.mkdir(parents=True, exist_ok=True)


def gemini_request(model, payload, timeout=180):
    if not API_KEY:
        raise RuntimeError("GEMINI_API_KEY GitHub Secret missing.")
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        + model + ":generateContent"
    )
    response = requests.post(
        url,
        headers={"x-goog-api-key": API_KEY},
        json=payload,
        timeout=timeout,
    )
    if not response.ok:
        raise RuntimeError(
            f"Gemini API error {response.status_code}: "
            f"{response.text[:1500]}"
        )
    return response.json()


def extract_text(response):
    try:
        parts = response["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts if p.get("text"))
    except (KeyError, IndexError, TypeError):
        raise RuntimeError("Gemini returned no text. Check model/API response.")


def generate_story():
    prompt = f"""
You are the Hindi chief writer for {CONFIG['CHANNEL']}.
Create one original, engaging, fact-conscious Hindi mystery story.
Choose a topic from Mystery, Unknown Facts, Real Mysteries, Suspense,
or Historical Mysteries.

Return JSON only, with this exact structure:
{{
  "story_title": "Hindi title",
  "category": "one category",
  "story_type": "Fiction or Real",
  "parts": [
    {{
      "part_number": 1,
      "title": "Short Hindi title",
      "script": "Complete Hindi narration of about 60-80 spoken words",
      "scenes": [
        {{"visual_prompt": "Detailed cinematic image prompt in English"}},
        {{"visual_prompt": "Detailed cinematic image prompt in English"}},
        {{"visual_prompt": "Detailed cinematic image prompt in English"}}
      ],
      "hashtags": ["Hindi", "Mystery"]
    }}
  ]
}}

Rules:
- Create 1 to {CONFIG['MAX_PARTS']} parts as needed.
- Each part must narrate naturally in 30-40 seconds (about 60-80 Hindi words).
- Split only at complete sentence/event boundaries. Never cut a sentence.
- Every part begins with a strong hook and continues the previous part.
- End non-final parts on suspense; final part must conclude the story.
- Put Part 1, Part 2 etc. in each part title.
- Each part must have exactly 3 distinct scene visual prompts.
- Visual prompts: vertical 9:16, cinematic realistic photography,
  no words, no captions, no logos, no watermark.
- If fictional, clearly mark the story as fictional in the script/description.
- For real events, do not invent details or claim the mystery is solved.
- Avoid unsupported sensational claims. Use natural Hindi in Devanagari.
- Return valid JSON only; no markdown fences.
"""
    data = gemini_request(
        CONFIG["TEXT_MODEL"],
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.8,
                "responseMimeType": "application/json",
            },
        },
    )
    raw = extract_text(data).strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
    story = json.loads(raw)

    parts = story.get("parts", [])
    if not parts:
        raise RuntimeError("Gemini returned an empty parts list.")

    # Keep part numbering stable and limit unexpected oversized output.
    story["parts"] = parts[:CONFIG["MAX_PARTS"]]
    for i, part in enumerate(story["parts"], start=1):
        part["part_number"] = i
        part.setdefault("title", f"{story.get('story_title', 'रहस्य')} - Part {i}")
        part.setdefault("hashtags", ["Hindi", "Mystery", "Shorts"])
        part.setdefault("scenes", [])
        if not part.get("script", "").strip():
            raise RuntimeError(f"Part {i} has an empty script.")
    return story


def generate_scene_image(prompt, filename):
    """Generate one still image using Gemini image generation."""
    full_prompt = (
        "Create a photorealistic cinematic vertical 9:16 scene for a Hindi "
        "mystery YouTube Short. " + prompt +
        " No text, no letters, no subtitles, no logo, no watermark."
    )
    data = gemini_request(
        CONFIG["IMAGE_MODEL"],
        {
            "contents": [{"parts": [{"text": full_prompt}]}],
            "generationConfig": {"responseModalities": ["IMAGE"]},
        },
        timeout=240,
    )
    parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    for item in parts:
        inline = item.get("inlineData") or item.get("inline_data")
        if inline and inline.get("data"):
            image_bytes = base64.b64decode(inline["data"])
            Path(filename).write_bytes(image_bytes)
            return filename
    raise RuntimeError(
        "Gemini image model returned no image. Check image model access/quota."
    )


def font_path():
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansDevanagariUI-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            return candidate
    return None


def fit_image(source, destination):
    image = Image.open(source).convert("RGB")
    target_w, target_h = CONFIG["VIDEO_WIDTH"], CONFIG["VIDEO_HEIGHT"]
    ratio = max(target_w / image.width, target_h / image.height)
    new_size = (int(image.width * ratio), int(image.height * ratio))
    image = image.resize(new_size, Image.Resampling.LANCZOS)
    left = (image.width - target_w) // 2
    top = (image.height - target_h) // 2
    image = image.crop((left, top, left + target_w, top + target_h))
    image.save(destination, quality=95)
    return destination


def make_caption(text, filename):
    width, height = CONFIG["VIDEO_WIDTH"], CONFIG["VIDEO_HEIGHT"]
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    fp = font_path()
    font = ImageFont.truetype(fp, 58) if fp else ImageFont.load_default()

    # Wrap by rendered width so Hindi text stays inside the screen.
    words = text.split()
    lines, current = [], ""
    for word in words:
        test = (current + " " + word).strip()
        if draw.textbbox((0, 0), test, font=font)[2] <= width - 150:
            current = test
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    lines = lines[:3]

    line_h = 82
    box_h = len(lines) * line_h + 54
    y0 = int(height * 0.67)
    draw.rounded_rectangle(
        (45, y0, width - 45, y0 + box_h),
        radius=28,
        fill=(0, 0, 0, 190),
        outline=(255, 190, 90, 230),
        width=3,
    )
    for i, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=font)
        tw = bbox[2] - bbox[0]
        draw.text(
            ((width - tw) // 2, y0 + 24 + i * line_h),
            line,
            font=font,
            fill=(255, 255, 255, 255),
            stroke_width=1,
            stroke_fill=(0, 0, 0, 255),
        )
    overlay.save(filename)
    return filename


async def create_voice(text, filename):
    tts = edge_tts.Communicate(
        text=text,
        voice=CONFIG["VOICE"],
        rate="+5%",
    )
    await tts.save(str(filename))


def split_caption_chunks(script, words_per_chunk=7):
    words = script.split()
    return [" ".join(words[i:i + words_per_chunk])
            for i in range(0, len(words), words_per_chunk)]


def create_video(part, total_parts, story):
    number = part["part_number"]
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", story["story_title"])[:35]
    audio_path = OUT / f"part_{number}.mp3"
    video_path = OUT / f"{safe_name}_Part_{number}.mp4"

    asyncio.run(create_voice(part["script"], audio_path))
    audio = AudioFileClip(str(audio_path))
    duration = audio.duration

    if duration < 24 or duration > 48:
        audio.close()
        raise RuntimeError(
            f"Part {number} voice duration is {duration:.1f}s. "
            "Expected roughly 30-40s; regenerate/shorten the script."
        )

    scene_prompts = [
        s.get("visual_prompt", "") for s in part.get("scenes", [])
        if s.get("visual_prompt")
    ]
    if not scene_prompts:
        audio.close()
        raise RuntimeError(f"Part {number} has no visual prompts.")

    scene_prompts = scene_prompts[:CONFIG["IMAGES_PER_PART"]]
    scene_clips = []
    temp_files = []

    try:
        per_scene = duration / len(scene_prompts)
        for idx, prompt in enumerate(scene_prompts, start=1):
            raw_img = OUT / f"raw_{number}_{idx}.png"
            fitted_img = OUT / f"scene_{number}_{idx}.jpg"
            generate_scene_image(prompt, raw_img)
            fit_image(raw_img, fitted_img)
            temp_files.extend([raw_img, fitted_img])
            clip = ImageClip(str(fitted_img)).set_duration(per_scene)
            scene_clips.append(clip)

        background = concatenate_videoclips(scene_clips, method="compose")
        chunks = split_caption_chunks(part["script"])
        caption_clips = []
        all_words = part["script"].split()
        cursor = 0

        for idx, chunk in enumerate(chunks):
            cap_path = OUT / f"cap_{number}_{idx}.png"
            make_caption(chunk, cap_path)
            chunk_words = len(chunk.split())
            start = duration * cursor / max(1, len(all_words))
            cap_duration = duration * chunk_words / max(1, len(all_words))
            caption_clips.append(
                ImageClip(str(cap_path))
                .set_start(start)
                .set_duration(cap_duration)
            )
            temp_files.append(cap_path)
            cursor += chunk_words

        final = CompositeVideoClip(
            [background] + caption_clips,
            size=(CONFIG["VIDEO_WIDTH"], CONFIG["VIDEO_HEIGHT"]),
        ).set_audio(audio).set_duration(duration)

        final.write_videofile(
            str(video_path),
            fps=CONFIG["FPS"],
            codec="libx264",
            audio_codec="aac",
            preset="ultrafast",
            threads=2,
            logger=None,
        )
        final.close()
        background.close()
        return video_path
    finally:
        for clip in scene_clips:
            try:
                clip.close()
            except Exception:
                pass
        audio.close()


def youtube_client():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build

    client_id = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
    refresh_token = os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip()

    if not all([client_id, client_secret, refresh_token]):
        print("YouTube OAuth secrets missing: videos will be created but NOT uploaded.")
        return None

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    creds.refresh(Request())
    return build("youtube", "v3", credentials=creds)


def upload_video(youtube, video_path, part, story, total_parts):
    from googleapiclient.http import MediaFileUpload

    privacy = os.getenv("YOUTUBE_PRIVACY_STATUS", "private")
    if privacy not in ("private", "unlisted", "public"):
        privacy = "private"

    title = part.get("title") or story.get("story_title", "Hindi Mystery")
    title = title[:90]
    hashtags = part.get("hashtags", ["Hindi", "Mystery", "Shorts"])
    tag_list = [re.sub(r"[^A-Za-z0-9]", "", str(t)) for t in hashtags]
    tag_list = [t for t in tag_list if t][:15]

    story_type = story.get("story_type", "Fiction")
    description = (
        f"{story.get('story_title', '')}\n\n"
        f"{part['script']}\n\n"
        f"Part {part['part_number']} of {total_parts}\n"
        f"Story type: {story_type}\n"
        f"AI-assisted storytelling | Rudraksh Thriller Stories\n\n"
        + " ".join("#" + str(t).replace(" ", "") for t in hashtags)
    )[:4900]

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tag_list + ["RudrakshThrillerStories", "Shorts"],
            "categoryId": "24",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(
        str(video_path),
        mimetype="video/mp4",
        chunksize=8 * 1024 * 1024,
        resumable=True,
    )
    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
    )
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"Upload progress: {int(status.progress() * 100)}%")
    print("Uploaded:", response.get("id"))
    return response.get("id")


def main():
    print("=== RUDRAKSH AI VIDEO FACTORY STARTED ===")
    story = generate_story()

    with open(OUT / "story.json", "w", encoding="utf-8") as f:
        json.dump(story, f, ensure_ascii=False, indent=2)

    parts = story["parts"]
    print("Story:", story.get("story_title"))
    print("Parts:", len(parts))

    youtube = youtube_client()
    for part in parts:
        print(f"Creating Part {part['part_number']} of {len(parts)}")
        video_path = create_video(part, len(parts), story)
        print("Video created:", video_path)

        if youtube:
            upload_video(youtube, video_path, part, story, len(parts))
        else:
            print("Upload skipped; add YouTube OAuth secrets to enable upload.")

    print("=== ALL PARTS FINISHED ===")


if __name__ == "__main__":
    main()
