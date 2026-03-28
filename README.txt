╔══════════════════════════════════════════════════════════╗
║   J.A.R.V.I.S  PC TOOL SERVER                           ║
║   Just A Rather Very Intelligent System                  ║
║   Created by Haseeb Ali                                  ║
╚══════════════════════════════════════════════════════════╝

HOW IT WORKS (NEW ARCHITECTURE)
--------------------------------
  [JARVIS Website]  ←→  Gemini AI  (in your browser)
       ↕
  [PC Tool Server]  ←  executes mouse/keyboard/apps on your PC

  • Gemini API key is entered on the WEBSITE — not here
  • This PC server ONLY executes tool commands from the website
  • No audio, no AI — just tool execution via WebSocket


REQUIREMENTS
------------
- Windows 10 or 11
- Python 3.10 or newer  →  python.org/downloads
  (Check "Add Python to PATH" during install!)
- Internet connection (for Cloudflare tunnel)


INSTALL STEPS
-------------
1. Install Python from python.org
   CHECK the box "Add Python to PATH"

2. Double-click install.bat
   (Right-click → Run as Administrator if needed)

3. Wait 1-2 minutes for packages to install

4. "JARVIS PC Server" shortcut appears on your Desktop


HOW TO CONNECT TO WEBSITE
--------------------------
1. Double-click "JARVIS PC Server" on Desktop
2. Server starts automatically
3. Cloudflare tunnel starts automatically
4. A WSS:// URL appears in the app (auto-copied to clipboard!)

5. Open the JARVIS website:
   https://jarvis-haseeb.vercel.app

6. Click the gear icon (⚙ Settings)
7. Enter your Gemini API key in the first field
   (Get free key: aistudio.google.com → Get API key)
8. Paste the WSS:// URL in "PC Server URL" field
9. Click "Save & Restart"

10. PC tools are now active! You'll see "PC" badge in website.


WHAT THE PC SERVER CAN DO
--------------------------
✓ Open applications (Chrome, Notepad, Spotify, etc.)
✓ Open any URL in Chrome
✓ Search YouTube
✓ Mouse click & move
✓ Type text via keyboard
✓ Press keyboard keys
✓ Take screenshots (saved to Desktop)
✓ Get system info (CPU, RAM, disk)
✓ Run shell commands
✓ List installed apps


FILES
-----
jarvis.py         PC Tool Server (main application)
install.bat       Installer (run this first)
requirements.txt  Python packages list
README.txt        This file


TROUBLESHOOTING
---------------
"Module not found" error:
  Run install.bat again as Administrator

Tunnel URL not appearing:
  Wait 30 seconds after starting
  Check your internet connection
  cloudflared.exe downloads automatically (~30MB, first run)

Website says "PC not connected":
  Make sure the WSS:// URL in website Settings matches
  the URL shown in the PC Server app
  Try clicking Start Server again

PyAutoGUI error (mouse/keyboard not working):
  Run: pip install pyautogui
  Some antivirus may block it — add exception

Port 7788 in use:
  The server tries to free it automatically
  Or restart your PC

══════════════════════════════════════════════════════════
Built by Haseeb Ali  |  Inspired by Tony Stark JARVIS
Gemini AI by Google  |  PC Tools via PyAutoGUI
══════════════════════════════════════════════════════════