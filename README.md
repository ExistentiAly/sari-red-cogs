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

2. **Deploy Cogs**:
   - Use the helper script:
     ```bash
     python deploy_cog.py <cog_name>
     ```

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

## Detailed Instructions

1. **Load your cog in Discord**:
   Once the bot is running, use the following commands in Discord:
   - `[p]addpath /path/to/cogs` (where `/path/to/cogs` is the absolute path to your `cogs/` folder)
   - `[p]load <cog_name>` (where `[p]` is your prefix)

## Troubleshooting
If you see "Command not found" for `redbot`, ensure you are using `conda run -n red-env` or have activated the environment correctly.

## Useful Commands

- `redbot-setup`: Manage instances.
- `pip install -r requirements.txt`: Reinstall dependencies if needed.
- `conda run -n red-env python -m unittest discover tests`: Run the test suite.
