# Rudraksh AI Video Factory

Hindi mystery-story YouTube Shorts automation.

## What it does
- Gemini generates a Hindi story and splits it into complete 30–40 second parts.
- Gemini image generation creates three still visuals per part.
- Edge TTS creates Hindi narration.
- MoviePy creates vertical 1080x1920 MP4 videos with Hindi captions.
- YouTube Data API uploads each part when OAuth secrets are configured.
- GitHub Actions can run daily at 10:00 AM India time or manually.

## Important
This creates Shorts from AI-generated still images with narration and captions.
It does **not** generate full-motion AI video clips. Image generation and Gemini API
usage may be billable or quota-limited; check your Google AI Studio/API billing and
model availability. Do not assume image generation is free.

YouTube upload is set to **private** by default. Change the workflow environment
variable `YOUTUBE_PRIVACY_STATUS` only after testing. Public upload needs the
channel owner's OAuth authorization.

## GitHub Secrets
Add these under Repository -> Settings -> Secrets and variables -> Actions:
- `GEMINI_API_KEY` (required)
- `YOUTUBE_CLIENT_ID` (required for upload)
- `YOUTUBE_CLIENT_SECRET` (required for upload)
- `YOUTUBE_REFRESH_TOKEN` (required for upload)

The YouTube OAuth client must be authorized by the Google account that owns
Rudraksh Thriller Stories. Enable YouTube Data API v3 and grant the
`https://www.googleapis.com/auth/youtube.upload` scope.

## Run
GitHub -> Actions -> Rudraksh Daily AI Shorts -> Run workflow.

Generated MP4s and story.json are saved as a workflow artifact for 7 days.
