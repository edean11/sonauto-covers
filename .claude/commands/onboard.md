Guide the user through setting up the sonauto-covers project step by step. Be friendly, concise, and wait for confirmation at each step before moving on. Use AskUserQuestion at every step so the user can confirm they're done or ask questions.

Follow these steps IN ORDER. Do NOT skip ahead. Do NOT run multiple steps at once.

## Step 1: Prerequisites

Automatically check for the required tools by running these commands:
1. `python3 --version` (need 3.11+)
2. `uv --version`

Report the results to the user:
- If both are present and Python is 3.11+, tell them they're all set and move on.
- If Python is missing or < 3.11, tell them they need to install Python 3.11+ and ask if they need help.
- If `uv` is missing, offer to install it by running `curl -LsSf https://astral.sh/uv/install.sh | sh`. Ask for confirmation before running the install.

Only ask the user a question if something is missing. If everything checks out, just confirm and move to step 2.

## Step 2: Spotify App Setup

Tell the user:
1. Go to https://developer.spotify.com/dashboard
2. Click "Create App"
3. Set the app name to anything (e.g. "Sonauto Covers")
4. Set the redirect URI to exactly: `http://127.0.0.1:8888/callback`
5. Check "Web API" under "Which API/SDKs are you planning to use?"
6. Save, then go to Settings to find the Client ID and Client Secret

Ask them to confirm they have their Spotify Client ID and Client Secret ready. Give them the option to ask questions if they're stuck.

## Step 3: Sonauto API Key

Tell the user:
1. Go to https://sonauto.ai/developers
2. Sign up or log in
3. Copy their API key (new accounts get 1500 free credits, enough for ~15 songs)

Ask them to confirm they have their Sonauto API key ready.

## Step 4: Configure .env

Check if `.env` already exists. If it does, tell the user they already have one and ask if they want to verify it or skip.

If it doesn't exist, run `cp .env.example .env` and tell the user to open `.env` in their editor and fill in the three values:
- SPOTIFY_CLIENT_ID
- SPOTIFY_CLIENT_SECRET
- SONAUTO_API_KEY

IMPORTANT: Do NOT read the .env file. Do NOT ask the user to paste their credentials. Just ask them to confirm they've filled in all three values.

## Step 5: Install Dependencies

Run `uv sync` and show the user the output. Ask them to confirm it succeeded.

## Step 6: Verify Setup

Tell the user you're going to run a quick verification to make sure everything is connected properly.

1. Run `uv run sonauto-covers balance` to verify the Sonauto API key works. Show them the output.
2. Run `uv run sonauto-covers login` to verify Spotify OAuth works. This may open a browser — tell them to expect that and to authorize the app.

Ask them to confirm both succeeded.

## Step 7: Dry Run Test

Tell the user you'll do a test dry-run to make sure the full pipeline works end to end (without spending any credits).

Ask them to paste a Spotify playlist URL they'd like to test with (or suggest they use any playlist from their library).

Then run: `uv run sonauto-covers cover "<PLAYLIST_URL>" "Talking Heads" --dry-run`

Show the output and explain that these are the prompts that would be sent to generate cover songs.

## Step 8: Done!

Congratulate the user. Give them a quick summary of available commands:

- `sonauto-covers go` — Interactive guided flow (recommended for getting started)
- `sonauto-covers cover <URL> "<ARTIST>"` — One artist covers every song
- `sonauto-covers mashup <URL>` — Artists randomly cover each other
- `sonauto-covers balance` — Check remaining credits
- `sonauto-covers login` / `logout` — Manage Spotify session

Remind them that `go` is the easiest way to get started — it handles login and walks them through everything interactively.
