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

### Add a Summary
To start summarizing a forum channel into a text channel:
```
[p]forumsummary add <forum_channel> <announcement_channel> <time_HH:MMTimezone> [interval_minutes]
```
- `<forum_channel>`: The forum you want to monitor.
- `<announcement_channel>`: The text channel where the summary will be posted.
- `<time_HH:MMTimezone>`: The time of day to send the summary (e.g., `09:00UTC` or `13:30America/New_York`).
- `[interval_minutes]`: (Optional) Minimum time between summaries in minutes. Defaults to 1440 (24 hours).

**Example:**
`[p]forumsummary add #general-discussion #news 09:00UTC 1440` (Summarizes every day at 09:00 UTC)
`[p]forumsummary add #general-discussion #news 09:00America/Los_Angeles 1440` (Summarizes every day at 09:00 local time, respecting DST)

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
- **Mention-based**: Threads are listed using their names with a clickable link for easy navigation.
