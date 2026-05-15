# Discord Red Cog Development Environment

This environment has been set up for creating Discord Red cogs.

## Prerequisites

- **Conda**: Installed and used to manage the Python 3.11 environment.

## Environment Details

- **Conda Environment Name**: `red-env`
- **Python Version**: 3.11
- **Red-DiscordBot Version**: 3.5.24 (installed in `red-env`)
- **Instance Name**: `dev-instance`
- **Data Path**: `./red_data`

## How to use

### First Run

If `conda activate red-env` fails with a message that conda must be initialized, you have two options:

#### Option A: Use `conda run` (Recommended)
You don't need to activate the environment. Just use `conda run -n red-env` before any command.

1. **Start the bot**:
   ```bash
   conda run -n red-env redbot dev-instance
   ```
   *Note: You will need to provide your bot token on the first run.*

#### Option B: Manually Source Conda
If you prefer activating the environment, run this first:
```bash
source /usr/etc/profile.d/conda.sh
conda activate red-env
```

#### Setting the token in your first run

1. Acquire a bot token from the [Discord Developer Portal](https://discord.com/developers/applications).
2. Start the bot with your token:
   ```bash
   conda run -n red-env redbot dev-instance --token <your_token> --prefix <your_prefix>
   ```

This will start the bot and set the token and prefix for the instance so that you can use the bot immediately.

### Deploying Cogs

#### Step 1: Ensure your bot is running
Run:
```bash
conda run -n red-env redbot dev-instance
```
*(If you get an error that conda is not initialized, try: `source /usr/etc/profile.d/conda.sh` before running)*

#### Step 2: Add your cogs path
In Discord, type:
```
[p]paths add /home/sariarra/dev/projects/sari-red-cogs
```
*(Replace `/home/sariarra/dev/projects/sari-red-cogs` with the actual absolute path to your repo if different)*

#### Step 3: Load the cog
In Discord, type:
```
[p]load <cog_name>
```

### Deploying via GitHub (Downloader)

If you are using Red's Downloader to install from a remote repo:

1. **Add the repo**:
   ```
   [p]repo add sari-red-cogs <your-repo-url>
   ```
2. **Install the cog**:
   ```
   [p]cog install sari-red-cogs forum_announcer
   ```
3. **Load it**:
   ```
   [p]load forum_announcer
   ```

### Tips
- **To reload**: `[p]reload <cog_name>`
- **To check loaded cogs**: `[p]cogs`

## Troubleshooting
If you see "Command not found" for `redbot`, ensure you are using `conda run -n red-env` or have activated the environment correctly.

## Useful Commands

- `redbot-setup`: Manage instances.
- `pip install -r requirements.txt`: Reinstall dependencies if needed.
- `conda run -n red-env python -m unittest discover tests`: Run the test suite.
