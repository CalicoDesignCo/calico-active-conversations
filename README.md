# Calico Active Conversations

A Windows task board for local Codex chats by Calico Design Co.

[Download for Windows x64](https://github.com/CalicoDesignCo/calico-active-conversations/releases/latest/download/CalicoActiveConversations-Setup.exe) · [Release notes](https://github.com/CalicoDesignCo/calico-active-conversations/releases/latest)

## Getting started

1. Run Codex on Windows 10 or 11 x64 with .NET Framework 4.8 and start a local chat.
2. Run the setup file. It installs for your account and includes Python. The installer is not Authenticode-signed. Check the published SHA-256 before running it.
3. Open **Calico Active Conversations** from Start or choose a desktop shortcut at the end of setup. The board opens in your default browser. Use that shortcut after restarting Windows.

Active begins with today's conversations. A new message or scheduled run brings a closed task back. Close for now removes the task from view. It leaves the original chat, folders and running work alone. Use Closed to reopen tasks and All chats to search by project or title. Click a title to open it in Codex.

Green bars show work in progress. A white question mark on red marks a question or a possible approval prompt. Waiting tasks come first in the default Active view. Click a status count to filter, then open the chat to respond in Codex. The board refreshes every second when visible. Use the sun or moon to switch themes.

The board looks for structured questions in the running turn since your last reply. It also looks for unresolved approval reviews and gives automatic reviews 30 seconds to finish. These are local cues. Slow tools may trigger a reminder, and some prompts may leave no detectable event. The board cannot answer or grant permissions.

## Updates

Click the version in the footer or open Help to check now or switch automatic installation off. While the app runs it checks the public GitHub release feed daily. It considers stable, newer versions only and verifies a version-bound RSA signature before starting setup. The server switches to the newly installed version after a startup check. Offline or failed checks leave the current version available. No GitHub login is required.

## Local data

The board reads local Codex conversation titles, project assignments, timestamps and turn status. For running turns, it also queries question counts and recent approval and tool event metadata in local history and logs. SQLite opens read-only. Message text, question contents, commands and log bodies are never returned to the board or sent to GitHub. Cloud-only chats and archives are excluded. It depends on the local Codex database format and the Windows Codex link handler. Future changes in Codex may require updates.

Your browser connects to a loopback service on port 43783. Keep board URLs and the local session key private. GitHub receives standard update requests, with no chat or project data. Data stays in the Windows profile under `%LOCALAPPDATA%\Calico Active Conversations`. On first start, previous board choices are copied if present. The original board stays separate. A custom absolute CODEX_HOME is supported.

Closing a browser tab leaves the service running until you sign out of Windows. Uninstall through Windows Settings > Apps. Your local board choices are retained. The browser saves the theme separately.

## Building

Use Windows x64 with the .NET Framework 4.8 compiler and NSIS 3.13. From PowerShell run `./build.ps1 -Compiler 'C:\path\to\makensis.exe'` using a fresh destination directory. The build verifies the official Python 3.14.11 embeddable archive against its [published hash](https://www.python.org/downloads/release/python-31411/). Pass -RuntimeZip to use an existing copy. Run `python -B -m unittest discover -v` with Python 3.12 or newer for the local tests.

The checked-in public key verifies official Calico releases. The maintainer uses -SignRelease with the matching private Windows key. Release the setup executable, its .sig and .sha256 as assets under the matching vX.Y.Z tag. Independent distributors should use their own key pair and change the repository in updates.py and ReleaseKey.cs before distribution.

## Version 1.0.1

Added a red question mark, a waiting count and filter, and priority for conversations that may need a response.

## Version 1.0.0

First Windows installer with automatic GitHub updates, a searchable task list, project filtering, working indicators and dark mode.

Independent software by Calico Design Co. See [NOTICE.txt](NOTICE.txt) for redistribution information.

