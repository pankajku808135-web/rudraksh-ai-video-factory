
import os
import re
import json
import asyncio
import requests
import edge_tts

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import (
    AudioFileClip,
    ImageClip,
    CompositeVideoClip
)

# =====================================
# RUDRAKSH AI VIDEO FACTORY
# =====================================

CONFIG = {
    "CHANNEL": "Rudraksh Thriller Stories",
    "LANGUAGE": "Hindi",
    "MODEL": "gemini-2.5-flash",
    "VOICE": "hi-IN-MadhurNeural",
    "VIDEO_WIDTH": 1080,
    "VIDEO_HEIGHT": 1920,
    "MIN_DURATION": 30,
    "MAX_DURATION": 40,
    "OUTPUT": "output"
}

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError("GEMINI_API_KEY missing!")

OUT = Path(CONFIG["OUTPUT"])
OUT.mkdir(exist_ok=True)


# =====================================
# GEMINI AI BRAIN
# =====================================

def generate_story():

    prompt = """
You are the autonomous Hindi content creator
of Rudraksh Thriller Stories.

Create an original, engaging Hindi mystery story.

Choose the topic yourself from:
Mystery, Unknown Facts, Real Mysteries,
Suspense and Historical Mysteries.

IMPORTANT RULES:

1. Write in natural Hindi.
2. Total story must be complete.
3. Each video part must be 30-40 seconds.
4. If story is long, split into multiple parts.
5. Never cut a sentence or event in half.
6. Maintain continuity between all parts.
7. Every part must have its own hook.
8. End non-final parts with suspense.
9. Final part must conclude the story.
10. Label each video Part 1, Part 2, etc.
11. Never present fictional stories as real.
12. Real historical claims must be accurate.
13. Aim for approximately 60-80 Hindi words per part.

Return valid JSON ONLY:

{
  "story_title": "Story name",
  "category": "Mystery",
  "story_type": "Fiction or Real",
  "parts": [
    {
      "part_number": 1,
      "title": "Video title",
      "hook": "Opening hook in Hindi",
      "script": "Complete Hindi narration",
      "ending": "Suspense or conclusion",
      "hashtags": ["Mystery", "Hindi"]
    }
  ]
}

Create as many parts as necessary.
Do not create empty parts.
"""

    url = (
        "https://generativelanguage.googleapis.com/"
        "v1beta/models/"
        + CONFIG["MODEL"]
        + ":generateContent"
    )

    response = requests.post(
        url,
        headers={"x-goog-api-key": API_KEY},
        json={
            "contents": [{
                "parts": [{"text": prompt}]
            }],
            "generationConfig": {
                "temperature": 0.8,
                "responseMimeType": "application/json"
            }
        },
        timeout=120
    )

    response.raise_for_status()

    result = response.json()
    output = result["candidates"][0]["content"]["parts"][0]["text"]

    return json.loads(output)


# =====================================
# HINDI AI VOICE
# =====================================

async def create_voice(text, filename):

    communicate = edge_tts.Communicate(
        text=text,
        voice=CONFIG["VOICE"],
        rate="+5%"
    )

    await communicate.save(str(filename))


# =====================================
# VIDEO BACKGROUND
# =====================================

def create_background(title, part_number, filename):

    width = CONFIG["VIDEO_WIDTH"]
    height = CONFIG["VIDEO_HEIGHT"]

    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)

    # Cinematic dark gradient
    for y in range(height):
        shade = int(10 + (y / height) * 28)
        draw.line(
            (0, y, width, y),
            fill=(shade, shade, shade + 15)
        )

    # Decorative light effects
    draw.ellipse(
        (750, 200, 1250, 700),
        fill=(30, 35, 65)
    )

    draw.ellipse(
        (-250, 1200, 400, 1850),
        fill=(35, 20, 45)
    )

    try:
        font = ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            58
        )
    except OSError:
        font = ImageFont.load_default()

    draw.text(
        (65, 100),
        "RUDRAKSH THRILLER STORIES",
        font=font,
        fill=(255, 190, 90)
    )

    draw.text(
        (65, 220),
        f"PART {part_number}",
        font=font,
        fill="white"
    )

    img.save(filename)


# =====================================
# CAPTION IMAGE
# =====================================

def make_caption(text, filename):

    width = CONFIG["VIDEO_WIDTH"]
    height = CONFIG["VIDEO_HEIGHT"]

    img = Image.new(
        "RGBA",
        (width, height),
        (0, 0, 0, 0)
    )

    draw = ImageDraw.Draw(img)

    try:
        font = ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            53
        )
    except OSError:
        font = ImageFont.load_default()

    # Wrap text
    words = text.split()
    lines = []
    current = ""

    for word in words:
        test = (current + " " + word).strip()

        if draw.textbbox((0, 0), test, font=font)[2] < 900:
            current = test
        else:
            if current:
                lines.append(current)
            current = word

    if current:
        lines.append(current)

    lines = lines[:4]

    line_height = 75
    box_height = len(lines) * line_height + 70
    top = (height - box_height) // 2

    draw.rounded_rectangle(
        (45, top, width - 45, top + box_height),
        radius=28,
        fill=(0, 0, 0, 205)
    )

    for i, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=font)
        text_width = bbox[2] - bbox[0]

        x = (width - text_width) // 2
        y = top + 30 + i * line_height

        draw.text(
            (x, y),
            line,
            font=font,
            fill="white"
        )

    img.save(filename)


# =====================================
# CREATE SHORT VIDEO
# =====================================

def create_video(part, total_parts):

    number = part["part_number"]

    script = part["script"]

    audio_path = OUT / f"part_{number}.mp3"
    background_path = OUT / f"bg_{number}.png"
    video_path = OUT / f"Rudraksh_Part_{number}.mp4"

    asyncio.run(create_voice(script, audio_path))

    audio = AudioFileClip(str(audio_path))
    duration = audio.duration

    create_background(
        part["title"],
        number,
        background_path
    )

    background = (
        ImageClip(str(background_path))
        .set_duration(duration)
    )

    # Split narration into caption segments
    words = script.split()
    chunks = [
        " ".join(words[i:i + 7])
        for i in range(0, len(words), 7)
    ]

    overlays = []
    start = 0

    for index, chunk in enumerate(chunks):

        caption_path = OUT / (
            f"caption_{number}_{index}.png"
        )

        make_caption(chunk, caption_path)

        segment_duration = duration * (
            len(chunk.split()) / len(words)
        )

        overlay = (
            ImageClip(str(caption_path))
            .set_start(start)
            .set_duration(segment_duration)
        )

        overlays.append(overlay)
        start += segment_duration

    final = CompositeVideoClip(
        [background] + overlays,
        size=(
            CONFIG["VIDEO_WIDTH"],
            CONFIG["VIDEO_HEIGHT"]
        )
    ).set_audio(audio).set_duration(duration)

    final.write_videofile(
        str(video_path),
        fps=24,
        codec="libx264",
        audio_codec="aac",
        preset="ultrafast",
        threads=2,
        logger=None
    )

    final.close()
    audio.close()

    return video_path


# =====================================
# MAIN AUTOMATION
# =====================================

def main():

    print("RUDRAKSH AI FACTORY STARTED")

    story = generate_story()

    parts = story.get("parts", [])

    if not parts:
        raise ValueError("AI did not generate any story parts.")

    # Save complete story
    with open(
        OUT / "story.json",
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            story,
            file,
            ensure_ascii=False,
            indent=2
        )

    total = len(parts)

    print("Story:", story["story_title"])
    print("Total Parts:", total)

    for part in parts:

        print(
            "Creating Part",
            part["part_number"],
            "of",
            total
        )

        video = create_video(part, total)

        print("Video Created:", video)

    print("ALL PARTS COMPLETED!")
    print("Check the output folder.")


if __name__ == "__main__":
    main()
