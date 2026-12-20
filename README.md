# Calico Active Conversations

A Windows task board for local Codex chats by Calico Design Co.

[Download for Windows x64](https://github.com/CalicoDesignCo/calico-active-conversations/releases/latest/download/CalicoActiveConversations-Setup.exe) · [Release notes](https://github.com/CalicoDesignCo/calico-active-conversations/releases/latest)

## Getting started

1. Run Codex on Windows 10 or 11 x64 with .NET Framework 4.8 and [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). Then start a local chat.
2. Run the setup file. It installs for your account and includes Python. The installer is not Authenticode-signed. Check the published SHA-256 before running it.
3. Open **Calico Active Conversations** from Start or choose a desktop shortcut at the end of setup. The board opens in its own window. After upgrading, close the old browser tab. Your task choices carry over.

Active begins with today's conversations. A new message or scheduled run brings a closed task back. Close for now removes the task from view. It leaves the original chat, folders and running work alone. Use Closed to reopen tasks and All chats to search by project or title. Click a title to open it in Codex.

Green bars show work in progress. A white question mark on red marks a question or a possible approval prompt. Waiting tasks come first in the default Active view. Click a status count to filter, then open the chat to respond in Codex. The board refreshes every second, including in the tray. Use the sun or moon to switch themes. The desktop window stores its own theme and defaults to dark.

## Desktop controls

- Select the split-window icon for **Compact view** and the pushpin for **Always on top**. Both settings persist across restarts.
- **Minimize** and **Close** hide the window in the Windows system tray. Look under the hidden icons arrow if necessary. Click to restore or right-click for settings and **Exit Calico**.
- **Start at sign-in** opens the tray monitor quietly. Change this from the tray menu or **Settings & help**.
- The red tray question mark reflects all waiting tasks in Active, even when a filter hides them. Windows notifications show a count without chat titles. Click one to see waiting tasks. Do Not Disturb and Windows notification settings can affect delivery.
- Startup and notifications default to on. Compact view and always on top default to off.

The board looks for structured questions in the running turn since your last reply. It also looks for unresolved approval reviews and gives automatic reviews 30 seconds to finish. These are local cues. Slow tools may trigger a reminder, and some prompts may leave no detectable event. The board cannot answer or grant permissions.

## Updates

Click the version in the footer or open Help to check now or switch automatic installation off. While the app runs it checks the public GitHub release feed daily. It considers stable, newer versions only and verifies a version-bound RSA signature before starting setup. The server switches to the newly installed version after a startup check. Offline or failed checks leave the current version available. No GitHub login is required.

## Local data

The board reads local Codex conversation titles, project assignments, timestamps and turn status. For running turns, it also queries question counts and recent approval and tool event metadata in local history and logs. SQLite opens read-only. Message text, question contents, commands and log bodies are never returned to the board or sent to GitHub. Cloud-only chats and archives are excluded. It depends on the local Codex database format and the Windows Codex link handler. Future changes in Codex may require updates.

The desktop app renders bundled files in its own WebView2 profile and talks directly to a local reader over process pipes. It needs no listening port or Chrome extension. GitHub receives standard update requests, with no chat or project data. Data stays in the Windows profile under `%LOCALAPPDATA%\Calico Active Conversations`. On first start, previous board choices are copied if present. The original board stays separate. A custom absolute CODEX_HOME is supported.

Uninstall through Windows Settings > Apps. This removes the sign-in entry and shortcuts and retains local choices.

## Building

Use Windows x64 with the .NET Framework 4.8 compiler and NSIS 3.13. From PowerShell run `./build.ps1 -Compiler 'C:\path\to\makensis.exe'` using a fresh destination directory. The build verifies the official Python 3.14.11 embeddable archive against its [published hash](https://www.python.org/downloads/release/python-31411/). Pass -RuntimeZip to use an existing copy. Run `python -B -m unittest discover -v` with Python 3.12 or newer for the local tests.

The checked-in public key verifies official Calico releases. The maintainer uses -SignRelease with the matching private Windows key. Release the setup executable, its .sig and .sha256 as assets under the matching vX.Y.Z tag. Independent distributors should use their own key pair and change the repository in updates.py and ReleaseKey.cs before distribution.

The build also verifies the Microsoft.Web.WebView2 1.0.4402.50 NuGet archive. Pass -WebViewZip to use a cached copy. Run setup with /S /VERIFYONLY for a temporary startup check. For synthetic testing, run compile.ps1 -BuildDir <build folder> -Smoke and then python -B smoke.py <build folder>. The --alert option sends one labeled Windows test notification.

## Version 1.1.0

Added a desktop window, compact view, always on top, tray monitoring, Windows notifications and automatic startup at sign-in.

## Version 1.0.1

Added a red question mark, a waiting count and filter, and priority for conversations that may need a response.

## Version 1.0.0

First Windows installer with automatic GitHub updates, a searchable task list, project filtering, working indicators and dark mode.

Independent software by Calico Design Co. See [NOTICE.txt](NOTICE.txt) for redistribution information.

