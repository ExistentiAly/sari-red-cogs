# Forum Summary

Periodically summarizes active and new threads in forum channels and posts them to configured text channels.

## Description

This cog helps keep your community informed about forum activity by providing periodic summaries. It tracks:
- **New Threads**: Threads created since the last summary.
- **Active Threads**: Threads that had activity (were unarchived or active) since the last summary.
- **Post Counts**: Shows the number of new posts in each thread during the lookback window.

## Installation

If you have this repository added to your Red-DiscordBot instance:
```
[p]cog install <repo_name> forum_summary
[p]load forum_summary
```

## Configuration

The cog uses a group command `[p]forumsummary` (or `[p]forumsummary`) for all administrative tasks. You must have `Manage Guild` permissions or the `Bot Admin` role to use these commands.

### Set Guild Timezone
Configure the server-wide timezone used for all summaries:
```
[p]forumsummary timezone <timezone>
```
- `<timezone>`: IANA timezone name (e.g., `America/New_York`, `Europe/London`, `UTC`).

### Set Weekly Summary Day
Configure the day of the week for all weekly summaries:
```
[p]forumsummary weeklyday <day>
```
- `<day>`: Monday-Sunday (e.g., `Monday`, `Friday`, `Sunday`).

### Add a Summary
To start summarizing a forum channel into a text channel:
```
[p]forumsummary add <forum_channel> <announcement_channel> <schedule> <time_HH:MM>
```
- `<forum_channel>`: The forum you want to monitor.
- `<announcement_channel>`: The text channel where the summary will be posted.
- `<schedule>`: Either `daily` or `weekly`.
- `<time_HH:MM>`: The time of day to send the summary in 24-hour format (e.g., `09:00` or `21:30`).

**Example:**
`[p]forumsummary add #general-discussion #news daily 09:00` (Summarizes every day at 09:00 in the guild's timezone)
`[p]forumsummary add #general-discussion #news weekly 12:00` (Summarizes every week on the configured `weeklyday` at 12:00)

### Remove a Summary
To stop summarizing a forum to a specific channel:
```
[p]forumsummary remove <forum_channel> <announcement_channel>
```

### List Summaries
To see all configured summaries in the current server:
```
[p]forumsummary list
```

### Test a Summary
To manually trigger a summary for testing (outputted to the current channel):
```
[p]forumsummary test <forum_channel>
```
- `<forum_channel>`: The forum you want to test the summary for.

This command uses the interval configured for that forum to determine the lookback window but does not update the `last_run` time for the automated summary.

## Features
- **Smart Tracking**: It checks both active and archived threads to ensure no activity is missed.
- **Discord Timestamps**: Uses Discord's relative timestamps to show exactly when the last period started.
- **Large Summary Support**: Automatically splits summaries into multiple fields or embeds if there is a lot of activity, ensuring no information is lost due to Discord limits.
- **Mention-based**: Threads are listed using their names with a clickable link for easy navigation.
