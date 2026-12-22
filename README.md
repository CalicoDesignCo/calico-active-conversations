# Calico Active Conversations

A Windows task board for local Codex chats by Calico Design Co.

[Download for Windows x64](https://github.com/CalicoDesignCo/calico-active-conversations/releases/latest/download/CalicoActiveConversations-Setup.exe) · [Release notes](https://github.com/CalicoDesignCo/calico-active-conversations/releases/latest)

## Getting started

1. Run Codex on Windows 10 or 11 x64 with .NET Framework 4.8 and [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). Then start a local chat.
2. Run the setup file. It installs for your account and includes Python. The installer is not Authenticode-signed. Check the published SHA-256 before running it.
3. Open **Calico Active Conversations** from Start or choose a desktop shortcut at the end of setup. The board opens in its own window. After upgrading, close the old browser tab. Your task choices carry over.

Active begins with today's conversations. A new message or scheduled run brings a closed task back. Close for now removes the task from view. It leaves the original chat, folders and running work alone. Use Closed to reopen tasks and All chats to search by project or title. Click a title to open it in Codex.

Green bars show work in progress. A white question mark on red marks a question or a possible approval prompt. Waiting tasks come first in the default Active view. Click a status count to filter, then open the chat to respond in Codex. The board refreshes every second, including in the tray. Use the sun or moon to switch themes. The desktop window stores its own theme and defaults to dark.

## Organize the board

Choose **Add section** to the right of **All chats**. Give it a name such as “Top of mind” or “For later”. Your sections appear beneath the fixed Active section. The Active tab counts all conversations on the board, and each section has its own count.

- Drag a conversation into a section or back to Active. You can drop onto collapsed headers. Click the six-dot grip to choose a destination without dragging. You can also use the grip in All chats or Closed to put an older chat on the board.
- Drag a section by its header to change the order. Use its gear to rename it, move it up or down, or remove it after confirmation. Removing a section returns its conversations to Active and leaves Codex unchanged.
- Select a chevron to collapse or expand a section. The board remembers your sections and their order and visibility on this PC. Waiting, check and working counts remain visible on collapsed headers. Click a status count above the board to see matching conversations across all sections.
- Moving a chat into a section gives it a permanent place there until you move it again or remove the section. New messages and scheduled runs keep it there. Close for now hides it and remembers its section for the next time it becomes active. Removing a section leaves closed chats closed.

## Conversation notes

Click the notepad to the left of a project. Type or paste a note. It saves automatically on this PC and stays with the conversation across moves, restarts and reactivation. A highlighted icon means a note is saved. Clearing all text removes the note file immediately. Check for **Deleted**. Earlier backups, pasted copies and external clipboard managers may retain data. Closing a conversation or removing a section leaves the note alone.

Windows protects every file with DPAPI for the current user. Other software running under that account could open a note without a passphrase. Select **Add passphrase** before typing sensitive content for an extra layer of encryption on that note. Enter it only inside Calico. There is no recovery for a forgotten passphrase. Unlock the note first to remove that protection. Passphrase protection uses Web Crypto with PBKDF2-HMAC-SHA256, 600,000 iterations and AES-256-GCM. The app does not save the passphrase. It keeps note data separate from Codex, board.json, search, tray alerts and update requests.

The editor closes when you switch away, minimize or leave it idle for two minutes. Compatible Windows screen capture is restricted while the editor is open. This cannot guarantee privacy against software with access to your screen, keyboard, memory or clipboard. Use a dedicated password manager for credentials. **Copy** copies the selection or the whole note. Calico requests exclusion from Windows clipboard history and sync and tries to clear its own copy after 30 seconds. It leaves newer clipboard content alone.

## Desktop controls

- Select the split-window icon for **Compact view** and the pushpin for **Always on top**. Both settings persist across restarts.
- **Minimize** and **Close** hide the window in the Windows system tray. Look under the hidden icons arrow if necessary. Click to restore or right-click for settings and **Exit Calico**.
- **Start at sign-in** opens the tray monitor quietly. Change this from the tray menu or **Settings & help**.
- The red tray question mark reflects all waiting tasks in Active, even when a filter hides them. Windows notifications show a count without chat titles. Click one to see waiting tasks. Do Not Disturb and Windows notification settings can affect delivery.
- Startup and notifications default to on. Compact view and always on top default to off.

The board looks for structured questions in the running turn since your last reply. It also looks for unresolved approval reviews and gives automatic reviews 30 seconds to finish. The board cannot answer or grant permissions.

Some connector and computer approvals appear only in Codex's live session. An amber exclamation mark flags a tool wait or computer action with no new recorded progress for 90 seconds, or a running task with no recorded progress for five minutes. It means **check the conversation**, since a slow task can also go quiet. New activity or completion clears the alert. The red question mark has priority over amber. Only tasks in Active contribute to tray alerts and notifications.

## Updates

While running, including in the tray, Calico checks the public GitHub release feed daily. **Check now** refreshes the list immediately. A newer stable release adds an Update badge beside Help. When Windows notifications are enabled, Calico also sends one notification for that version. Click either to open the update controls. Windows notification settings can affect delivery.

With automatic installation on, the app schedules installation one minute after finding a new version. Turn off **Install verified updates automatically** to cancel the countdown. With it off, checks and notices continue and **Install now** starts the update. The app rechecks the offered version and verifies the installer signature before starting setup. A failed check leaves the current version available. No GitHub login is required.

The app restarts after setup. **What’s new** appears the first time you open the new version, including after an automatic update in the tray. Dismiss it with **Got it** and reopen it anytime from **Settings & help**. The release summary is bundled with the app.

## Local data

The board reads local Codex conversation titles, project assignments, timestamps and turn status. For running turns, it also queries question counts and recent approval and tool event metadata in local history and logs. SQLite opens read-only. Message text, question contents, commands and log bodies are never returned to the board or sent to GitHub. Cloud-only chats and archives are excluded. It depends on the local Codex database format and the Windows Codex link handler. Future changes in Codex may require updates.

The desktop app renders bundled files in its own WebView2 profile and talks directly to a local reader over process pipes. It needs no listening port or Chrome extension. GitHub receives standard update requests, with no chat or project data. Data stays in the Windows profile under `%LOCALAPPDATA%\Calico Active Conversations`. On first start, previous board choices are copied if present. The original board stays separate. A custom absolute CODEX_HOME is supported.

Uninstall through Windows Settings > Apps. This removes the sign-in entry and shortcuts and retains local choices.

## Building

Use Windows x64 with the .NET Framework 4.8 compiler and NSIS 3.13. From PowerShell run `./build.ps1 -Compiler 'C:\path\to\makensis.exe'` using a fresh destination directory. The build verifies the official Python 3.14.11 embeddable archive against its [published hash](https://www.python.org/downloads/release/python-31411/). Pass -RuntimeZip to use an existing copy. Run `python -B -m unittest discover -v` with Python 3.12 or newer for the local tests.

The checked-in public key verifies official Calico releases. The maintainer uses -SignRelease with the matching private Windows key. Release the setup executable, its .sig and .sha256 as assets under the matching vX.Y.Z tag. Independent distributors should use their own key pair and change the repository in updates.py and ReleaseKey.cs before distribution.

The build also verifies the Microsoft.Web.WebView2 1.0.4402.50 NuGet archive. Pass -WebViewZip to use a cached copy. Run setup with /S /VERIFYONLY for a temporary startup check. For synthetic testing, run compile.ps1 -BuildDir <build folder> -Smoke and then python -B smoke.py <build folder>. The --alert option sends one labeled Windows test notification.

## Version 1.4.1

Fixed a Windows issue that could leave the board minimized when reopening it from the taskbar or system tray. Exiting while minimized preserves the last visible window size and position.

## Version 1.4.0

Added an update badge, Windows notifications for available versions and a What’s New dialog after installation. Automatic checks and installation are separate. To test the update notice with a synthetic feed, add --update-alert to the smoke test command. It sends one clearly labeled Windows test notification.

## Version 1.3.0

Added per-conversation private notes in the Windows app with automatic saving, optional passphrases and delete-on-clear.

## Version 1.2.1

Conversations keep their saved section during new activity and when reopening after Close for now. Existing section assignments from 1.2.0 carry over.

## Version 1.2.0

Added named sections, drag-and-drop for chats and section order, collapsible headers with status counts, and section settings.

## Version 1.1.1

Added amber alerts for quiet conversations in the dashboard, status filters, system tray and Windows notifications. Unrelated log activity no longer pushes approval events out of the recent review window.

## Version 1.1.0

Added a desktop window, compact view, always on top, tray monitoring, Windows notifications and automatic startup at sign-in.

## Version 1.0.1

Added a red question mark, a waiting count and filter, and priority for conversations that may need a response.

## Version 1.0.0

First Windows installer with automatic GitHub updates, a searchable task list, project filtering, working indicators and dark mode.

Independent software by Calico Design Co. See [NOTICE.txt](NOTICE.txt) for redistribution information.
