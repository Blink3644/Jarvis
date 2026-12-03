# Tests to run on a real PC

For version: 0.1.9.5

GitHub already runs the automated tests for every change. This list is only the things a computer can't
check by itself: talking to Jarvis, listening to it, clicking around the settings, or using two PCs.
Anyone can do these. You don't need to be a programmer.

How to do a test:
- Do the steps in order. Words in quotes are what you say out loud, for example "Hey Jarvis, what time is it?"
- Each step says what should happen. If it does, the step passed.
- If something goes wrong: open Settings, go to About, click "Open logs folder", open jarvis.log, and copy
  the last 30 or so lines. Send them to the Jarvis owner with the test number and the step that failed.
  Never send your API keys or passwords.
- When a whole test passes, tell the owner. They take it off this list.

In this app: open Settings and click the "?" button at the bottom left to see this list.

## 1. Linked PCs: two Jarvis PCs at home
Added: 2026-12-01 (Jarvis Link v1)
You need: two Windows PCs with Jarvis, both on the same home Wi-Fi or network. Call them PC A and PC B.
1. On both PCs: Settings > Linked PCs. Switch on "Let other Jarvis PCs on my home network find this one" at the top, give the PC a name you can say easily (for example "laptop"), and click Save. If Windows Firewall asks about Python, tick "Private networks" only, then click Allow. Expected: the status line says the link is on.
2. On PC A: click "Pair a new PC (show a code)". Expected: a big 6-digit code appears.
3. On PC B: PC A should appear under "Jarvis PCs found on your network". Type the code from PC A into the "6-digit code" box and click Pair next to PC A. (If PC A doesn't appear, type PC A's address in the address box and click "Pair by address" instead.) Expected: both PCs say they're paired and show the same 4 words.
4. On PC B say: "Hey Jarvis, is <PC A's name> on?" Expected: Jarvis says it is on.
5. On PC B say: "Hey Jarvis, tell <PC A's name> dinner's ready." Expected: PC A says and shows "Message from <PC B's name>: dinner's ready."
6. On PC A, under Paired PCs, switch off "Intercom" for PC B. Repeat step 5. Expected: PC B says PC A doesn't allow that. Switch it back on afterwards.
7. On PC A, right-click the tray icon and click Mute mic. Repeat step 5. Expected: PC B says PC A has its microphone muted. Unmute PC A afterwards.
8. Right-click the tray icon on each PC. Expected: a "Linked PCs" menu lists the other PC.
9. On PC A, click Remove next to PC B. Then on PC B say: "Hey Jarvis, is <PC A's name> on?" Expected: PC B says PC A removed the link.

## 2. ClickUp heads-up before a task is due
Added: 2026-12-01
You need: a ClickUp account already connected in Settings > Integrations (see test 5 if it isn't).
1. Settings > Integrations > ClickUp: switch on "Heads-up: Jarvis says when one of your tasks is almost due", set "Minutes before the task is due" to 30, click Save.
2. In ClickUp, make a task assigned to you, due today, with a due TIME about 20 minutes from now.
3. Wait up to 5 minutes. Expected: Jarvis says "Heads up: ClickUp task <name> is due in <N> minutes." It says it only once.
4. Make another task due today with NO time (date only). Expected: no heads-up for that one.

## 3. Calendar heads-up, morning brief and reminders
Added: 2026-11-19
You need: for step 1 only, Google Calendar connected in Settings > Integrations (see test 5).
1. Settings > Integrations > Google Calendar: switch on "Heads-up: Jarvis says when an event is about to start", set the minutes to 10, click Save. Make a Google Calendar event that starts in about 15 minutes. Expected: within 5 minutes of it being 10 minutes away, Jarvis says the event is about to start, once.
2. Settings > General: switch on "Morning brief", set the time to 2 minutes from now (for example 14:05), click Save. Expected: at that time Jarvis says the greeting and the weather (and calendar/ClickUp items if set up).
3. Say: "Hey Jarvis, remind me to stretch in 2 minutes." Expected: after 2 minutes Jarvis says the reminder.
4. Say: "Hey Jarvis, remind me to check the oven in 5 minutes." Quit Jarvis from the tray, wait 6 minutes, start it again. Expected: Jarvis says "While I was off..." and the reminder.
5. Settings > General: switch "Morning brief" off and click Save. Say: "Hey Jarvis, give me my morning brief." Expected: Jarvis still says the greeting and the weather (and calendar/ClickUp items if set up), at any time of day. Switching "Morning brief" back on afterwards still gives the automatic one at its time. (Added 2026-12-02.)

## 4. Gemini Live voice mode (experimental)
Added: 2026-11-17
You need: a Google Gemini key. A free key may have no Live quota at all; then step 3's message is the expected result.
1. Settings > Voice: switch on "Live voice mode", click Save.
2. Say: "Hey Jarvis", then talk normally: "What's the weather like today?" Expected: a natural spoken answer, faster than normal.
3. If instead Jarvis says Live mode is out of quota, that is fine: check that it still answers your question the normal way.
4. Ask a follow-up straight away without "Hey Jarvis". Expected: it answers.
5. Say: "Set a timer for one minute." Expected: the timer is set and goes off after a minute.
6. While it is talking, talk over it. Expected: it stops and listens.
7. Stay quiet for 20 seconds. Expected: the Live conversation ends and "Hey Jarvis" is needed again.
8. Switch "Live voice mode" off and click Save afterwards.

## 5. Google Calendar and ClickUp basics
Added: 2026-11-17
You need: a Google account and/or a ClickUp account. Skip the part you don't use.
1. Before setting anything up, say: "Hey Jarvis, what's on my calendar today?" Expected: Jarvis says it can't check your calendar, and nothing crashes.
2. Calendar: Settings > Integrations > "Setup guide" and follow it (about 10 minutes). Expected: the status says "Connected." Click Save.
3. Say: "Hey Jarvis, what's on my calendar today?" Expected: it reads today's events, or says the day is clear.
4. Say: "Hey Jarvis, add dentist to my calendar tomorrow at 3pm." Expected: it reads back the day and time and asks you to confirm. Say "yes". The event appears in Google Calendar at 3 pm.
5. Ask for another event and say "no". Expected: nothing is added.
6. ClickUp: in ClickUp click your avatar (bottom left) > Settings > Apps > API Token > Generate > Copy. In Settings > Integrations paste it in the ClickUp box and click Connect. Expected: "Connected to the ... workspace". Pick a list, click Save.
7. Say: "Hey Jarvis, what are my ClickUp tasks?" Expected: your open tasks, soonest due first.
8. Say: "Hey Jarvis, add a ClickUp task to call the bank on Friday." Expected: it asks to confirm. Say "yes". The task appears in your chosen list, due Friday.
9. Settings > General > Greeting at startup: "Daily brief", Save, quit Jarvis and start it again. Expected: greeting, weather, today's events and tasks due today.

## 6. Learn about me
Added: 2026-11-19
1. Settings > Memory & privacy: switch on "Learn about me", click Save.
2. Say: "Hey Jarvis, my favourite food is lasagne." Then: "Hey Jarvis, that's all, thanks." Wait a minute.
3. Settings > Memory & privacy > "What Jarvis knows". Expected: a fact about lasagne is listed. Edit it and click Save, then delete it. Expected: both changes stick after closing and reopening Settings.
4. Start a game. Say: "Hey Jarvis, in this game I always play as a mage." End the conversation, wait a minute. Expected: the new fact shows that game's name in its game box.
5. Say: "Hey Jarvis, what do you know about me?" Expected: it lists the facts. Say "forget everything you know about me" and say "yes" when asked. Expected: the list is empty.

## 7. Copy to clipboard
Added: 2026-11-17
1. Say: "Hey Jarvis, what's the weather today?" then "Hey Jarvis, copy that." Paste (Ctrl+V) into Notepad. Expected: the weather answer is pasted.
2. Say: "Hey Jarvis, copy the word banana to my clipboard." Paste into Notepad. Expected: "banana".

## 8. Spotify starts fast
Added: 2026-11-22
You need: Spotify connected in Jarvis, and Spotify closed.
1. Say: "Hey Jarvis, play some music on Spotify." Expected: Jarvis says "Opening Spotify, one moment." and music starts within about 10 seconds.

## 9. Custom wake word
Added: 2026-11-17
You need: about an hour, and a Google account for the free online notebook.
1. Settings > Voice: click "Train a custom wake word (advanced)..." and follow the steps in that window to train and import your own word.
2. Pick it in the "Wake word" list and click Save. Expected: saying your word wakes Jarvis, and "Hey Jarvis" no longer does.
3. Set the list back to "Hey Jarvis" and click Save afterwards.

## 10. Everyday app checks
Added: 2026-11-17 (steps 3 to 5 added 2026-12-01)
1. Play a game in borderless or windowed mode with Jarvis running. Expected: no noticeable FPS drop, and you can click through the panel.
2. Settings > General: tick "Start Jarvis when Windows starts", Save, restart the PC. Expected: Jarvis starts by itself. Untick it afterwards if you don't want that.
3. Right-click the Jarvis tray icon and click "Move on-screen panel". Expected: the panel appears and says "Drag me where you want me". Drag it somewhere else, then double-click it. Expected: the hint goes away, the tray item is no longer ticked, and you can click through the panel again.
4. Quit Jarvis from the tray and start it again, then say "Hey Jarvis, what time is it?" Expected: the panel shows up in the spot you dragged it to.
5. Right-click the tray icon and click "Mute mic", then point at the icon without clicking. Expected: the little hover text says "Jarvis ... - mic muted". Click "Mute mic" again to turn the mic back on.

## 11. Other AI providers (only if you have a key)
Added: 2026-11-17
You need: an OpenAI or Anthropic API key. Groq is already confirmed.
1. Settings > AI: add the provider, paste the key, click "Test key". Expected: a list of models.
2. Move it to the top with "Move up", click Save. Say: "Hey Jarvis, what's the capital of Japan?" Expected: a correct answer.
3. Say: "Hey Jarvis, look at my screen, what do you see?" Expected: it describes the screen.

## 12. This test list in Settings
Added: 2026-12-01
1. Open Settings and click the "?" at the bottom left, next to "Tests to run". Expected: a window "Tests to run on a real PC" opens with bold headings and numbered steps, and you can scroll it.
2. Settings > About > "Show tests to run". Expected: the same window opens.

## 13. Jamaican Jarvis
Added: 2026-12-01
Runs on the CPU: no graphics card needed. The first use downloads about 115 MB, so be online.
1. Settings > Personality: pick "Jamaican (light Patois)". In the voice list pick "jamaican". Click Save.
2. Say: "Hey Jarvis, what time is it?" Expected: a reply in light Patois on screen that's easy to read, in normal spelling like "Wah gwaan, boss! It's 3 o'clock." (not sound-it-out spellings like "kompyuuta" or "tudeh"). The first reply or two may still be in the normal British voice while the Jamaican voice downloads (up to a minute or two).
3. After a minute, say: "Hey Jarvis, set a timer for 10 minutes." Expected: a Jamaican-accented voice answers, and the spoken words start within about 3 seconds of you finishing. Tell the owner which words were hard to understand.
4. Say: "Hey Jarvis, set the volume to 40 and take a screenshot." Then: "Hey Jarvis, remember my keys are in the car." Expected: "40", "volume" and "screenshot" are easy to understand (these words were respelled on 2026-12-01). Say "remember" twice more: Jarvis may say it a slightly different way each time, which is on purpose.
5. (Added 2026-12-02) Say: "Hey Jarvis, what's the weather like, and is it going to rain?" Expected: the Jamaican voice takes a short breath-like pause at the comma instead of running everything together, sounds livelier than before (pitch goes up and down), and is no louder than the British voice.
6. Settings: put Personality back to "Butler" and the voice back to "en-GB-RyanNeural", then Save. Expected: Jarvis sounds normal again.

## 14. Hardware notes next to settings
Added: 2026-12-01
1. Open Settings > Voice. Expected: under "Use graphics card for speech" a grey line starts "Hardware:" and says it needs a DirectX 12 graphics card and that AMD, Intel and NVIDIA all work. Under the speech recognition model and the wake word, grey lines say no graphics card is needed.
2. Settings > AI: add "Ollama (local)". Expected: its box has a grey "Hardware:" line saying it needs a strong graphics card (NVIDIA, or a supported AMD Radeon card).
3. Settings > Integrations, OBS section. Expected: a grey "Hardware:" line about OBS's video encoder (NVIDIA NVENC, AMD AMF or Intel Quick Sync).
4. Settings > About. Expected: a "What your PC needs" list.
5. Type "graphics" in "Search settings". Expected: it finds the hardware lines and jumps to a page that has one.
6. Check the lines fit in the window and aren't cut off.

## 15. New look of the menus
Added: 2026-12-01
1. Open Settings. Expected: a JARVIS name at the top left, a search box that says "Search settings...", and the page you're on has a cyan bar next to it. Click through every page: each has a big title, a grey line under it, and its settings grouped in rounded boxes. Nothing overlaps or gets cut off, and you can scroll to the bottom of each page.
2. Settings > General: click "Start Jarvis when Windows starts" (it's now an on/off switch). Click Cancel, open Settings again. Expected: the switch is back to how it was. Switch it on, click Save, open Settings again. Expected: it stays on. Put it back how you like it and Save.
3. Settings > Voice: click the small "?" next to the sensitivity slider. Expected: a small dark window in the same style explains it; OK closes it.
4. Settings > About > Check for updates. If an update shows, click Update. Expected: a "Yes / No" window in the same style asks first. Click No (nothing happens).
5. Click the "?" at the bottom left. Expected: the test list opens, and each test's title sits in a shaded band.
6. Right-click the Jarvis tray icon. Expected: thin lines under "Jarvis <version>" and above "Quit".
7. Windows Settings > Personalization > Colors: switch between Light and Dark, then open Jarvis Settings again. Expected: it's readable in both.

## 16. Pop-up looks
Added: 2026-12-01
1. Open Settings > Look. Click the "Look of the on-screen panel" list. Expected: 7 looks: Arc Reactor (glowing orb), Holo Glass, Tactical, Waveform, Orbit, Neon, Minimal.
2. Pick each look in turn and click "Preview" under the list. Expected: the pop-up shows that look for about 6 seconds with a sample answer and moving parts, then goes away. Nothing is saved yet.
3. Check the edges up close. Expected: smooth rounded corners and soft glows with no jagged or blocky pixels, and you see your desktop through the corners, around the glows and in the gap between Orbit's ring and its speech bubble (no black boxes).
4. Pick Arc Reactor, click Save, and say "Hey Jarvis, what's the weather like tomorrow?" Expected: the header says LISTENING (green), then THINKING (amber), then SPEAKING. While Jarvis talks, the little lines around the reactor jump with his voice.
5. Repeat step 4 with each of the other looks. Expected: every look shows your question in quotes and the answer under it, and its colours change for listening, thinking and speaking.
6. Right-click the tray icon and click "Move on-screen panel". Expected: the panel gets a bright outline and the header says MOVE MODE. Drag it somewhere, then double-click it. Expected: it stays where you put it.
7. Play a game with the panel showing. Expected: no noticeable drop in frame rate.
8. If Windows display scaling is above 100% (Settings > System > Display > Scale), check the panel. Expected: it's sized to match, and the text is sharp, not blurry.

## 17. Settings window themes
Added: 2026-12-01 (changes straight away since 2026-12-02)
1. Open Settings > Look. In the Settings window box, click "Look of this settings window". Expected: 8 choices: Jarvis (standard), Arc Reactor, Holo Glass, Tactical, Waveform, Orbit, Neon, Minimal. A new install starts on Jarvis (standard).
2. Pick Arc Reactor and click Save. Expected: the window changes straight away (no need to close it), stays on the same page, and shows dark blue colours, a small reactor badge with "J.A.R.V.I.S" at the top left, and cyan corner brackets on each box.
3. Repeat step 2 for each of the others. Expected:
   - Holo Glass: a glowing glass orb badge and rounded boxes with pill-shaped headings.
   - Tactical: a cyan "JARVIS // CFG" bar with a clock and a hexagon, square corners, typewriter-style text, and cyan bars as box headings.
   - Waveform: a band of cyan-to-green bars at the top, and a thin row of small bars along the bottom of each box.
   - Orbit: a ring badge with two little moons, and very round boxes.
   - Neon: a glowing pink ring badge and pink outlines round the boxes.
   - Minimal: flat dark grey with no boxes, just the small blue orb next to "Jarvis", and grey section names.
4. In each theme, look closely at the badge, the corners and the wave bars. Expected: smooth edges, no jagged or blocky pixels. If Windows display scaling is above 100%, the badge is sharp, not blurry.
5. In any theme other than standard, click the "?" at the bottom left, and click a "?" next to a setting. Expected: both windows use the same colours.
6. Click through every page in two or three themes. Expected: everything is readable and nothing is cut off.
7. Put it back to Jarvis (standard) and click Save. Expected: the normal look is back straight away.
8. Change a theme while the Voice page is open and you're talking. Expected: after Save the mic level bar still moves.

## 18. Send feedback button
Added: 2026-12-01
No graphics card needed. For step 4 you need a free GitHub account (github.com/signup).
1. Open Settings and click "Send feedback" at the bottom left. Expected: a "Send feedback" window opens with a Type list, a text box, and the last lines of the log in a box below.
2. Read the log box. Expected: no API keys, no email addresses and not your Windows user name (it shows [YOU] instead). Tell the owner if you see anything private.
3. Click "Open on GitHub" with the text box empty. Expected: it says "Write a few words first." and nothing opens.
4. Type "This is a test of the feedback button, please close it" and click "Open on GitHub". Expected: your browser opens a new issue on the Jarvis page with the title, your words, the Jarvis and Windows version and the log lines filled in. Press "Create" (or Submit). Expected: the issue has the "feedback" label.
5. Back in the window, untick "Include the last lines of the log" and click "Copy". Paste into Notepad. Expected: your words and the version line, with no log lines.
6. Right-click the Jarvis tray icon. Expected: a "Send feedback..." item, which opens the same window.

## 19. Pop-up: smooth spinning, width and orb side
Added: 2026-12-01
No graphics card needed.
1. Open Settings > Look, pick the Orbit look, click Save, and say "Hey Jarvis, tell me a long story about a dragon." Watch the rings while it goes from listening to thinking to speaking. Expected: the rings turn smoothly and speed up or slow down gently, with no jumps or stutter. Try the same with Arc Reactor.
2. Right-click the tray icon and click "Move on-screen panel". Move the mouse over the panel's left or right edge. Expected: the mouse pointer turns into a left-right arrow.
3. Drag the right edge to the right, then the left edge to the left. Expected: the panel gets wider smoothly, the text re-wraps to fill it, and the other edge stays where it was. It stops growing at a certain width, and stops shrinking at a certain width.
4. Drag the middle of the panel. Expected: it moves (it doesn't resize). Double-click it to finish.
5. Quit Jarvis (tray > Quit) and start it again. Say "Hey Jarvis, what time is it?" Expected: the panel is the width you left it, in the same spot.
6. Switch to another look in Settings and Save. Expected: that look has its own normal width (each look remembers its own width).
7. In Settings > Look, set "Side of the panel the orb sits on" to Right and click "Preview". Expected: the orb is on the right and the text on the left. Save, then ask Jarvis something. Expected: same, in every look.

## 20. First-time setup guide
Added: 2026-12-02
No graphics card needed (except Ollama in step 4, see there).
1. Pretend to be a new friend: in Settings > AI, note your key somewhere safe, then remove it (or test on a second PC). Quit Jarvis and start it again. Expected: a "Welcome to Jarvis" window opens with "Hi, I'm Jarvis." and "Step 1 of 4".
2. Step 1: type a name, pick a personality and how it replies, click Next.
3. Step 2: click Next with no key. Expected: a short orange line says to paste the key first. Click "Get a free key". Expected: Google's key page opens in your browser. Paste your key, click Test. Expected: a green line says the key works. Click Next.
4. Go Back to step 2 and click "Use a different AI instead". Expected: an "AI service" list (OpenAI, Anthropic Claude, Groq, OpenRouter, Mistral, Ollama), a "Get a key" button, a key box and a Model box, and a note that web search and "listen to this" need Gemini. Ollama also says it needs a strong PC and that an AMD or NVIDIA graphics card makes it faster. If you have a key for one of them, paste it and click Test. Expected: the Model box fills with that service's models. Click "Use Google Gemini" to go back.
5. Step 3: pick your mic and talk. Expected: the bar moves. Click "Try Hey Jarvis" and say it. Expected: after about 10 seconds a line says the score and "Good".
6. Step 4: type your city, click Finish, and say "Hey Jarvis, what time is it?" Expected: Jarvis answers, and Settings shows everything you picked (name, personality, mic, city).
7. Start over (remove the key again), restart, and click "Set up later". Expected: the guide closes and Settings opens, like before.

## 21. Extra features guide and hover descriptions
Added: 2026-12-02 (steps 1, 2 and 2b updated after the first test)
No graphics card needed, except "Better hearing" in step 4.
1. Open Settings > General and click "Extra features guide...". Expected: Settings closes and "What else can I do for you?" opens, with Everyday, Gaming, Personal and Advanced groups. Every row has a coloured tag: Any PC, Graphics card or Internet. Features you already have on are ticked and say "on" in green (Spotify, Calendar, ClickUp, OBS, Linked PCs and a custom wake word say "change it in Settings").
2. Rest the mouse on a row for half a second, on the name, the checkbox and the tag. Expected: exactly one small box explains the feature and its hardware. It goes away when you move off or click.
2b. Untick a feature that is on (for example Morning brief). Expected: it says "turning off" in orange, the summary lists it as "(turning off)", and after Save it is off in Settings.
3. Click Next with nothing ticked. Expected: an orange line asks you to tick one. Tick Morning brief, Spotify and Better hearing. Expected: the button says "Next (3 picked)".
4. Morning brief: type "whenever" as the time and click Next. Expected: an orange line asks for a time like 07:30. Type 07:30 and click Next. Spotify: click Next. Better hearing: click "Check my PC". Expected: it names your graphics card (for example AMD Radeon ...) and says it should work.
5. On the summary, click Save. Expected: the guide closes and Settings opens on Integrations (to sign in to Spotify). On General, Morning brief is on at 07:30. On Voice, the graphics card speech option is on.
6. In Settings, rest the mouse on "Personality", "Microphone" and the "Learn about me" switch. Expected: each shows a short description. Only "Conversation history", "Let Jarvis look at your screen" and "Wake word sensitivity" still have a "?" button.
7. Run the first-time guide (test 20) with "Show me the extra features next" on. Expected: after Finish, the extra features guide opens. With it off, it doesn't.

## 22. Settings sidebar in groups, and minimize to the tray
Added: 2026-12-02
No graphics card needed.
1. Open Settings. Expected: the list on the left has two small blue headings, "JARVIS" (General, Look, Voice, AI, Memory & privacy) and "WHAT JARVIS CAN DO" (PC & games, Screen & audio, Routines, Integrations, Linked PCs), then a thin line, About, and Minecraft greyed out. Nothing is cut off at the bottom.
2. Click AI. Expected: one list of AI services. The Google Gemini card has the key box, "Test key", "Main model" and "Backup model". Click "Test key". Expected: "Key works." Below the list are today's free requests and Smart tools.
3. On the AI page, add OpenAI (or any service) and click "Move up" on it. Expected: the list redraws in the new order and anything you typed in the Gemini boxes is still there. Click Cancel so nothing is saved (or remove it again and Save).
4. Click Look: the pop-up look, orb side and settings window look are there, and "Preview" works. Click Memory & privacy: your notes, "Learn about me", "What Jarvis knows" and Conversation history are there. Click Screen & audio: "Let Jarvis look at your screen", the never-screenshot list and the PC audio seconds are there.
5. Type "screenshot" in the search box. Expected: it jumps to Screen & audio and lights up the matching lines.
6. General > "Startup and tray": switch on "Minimize to the tray instead of the taskbar" and click Save. Click the window's minimize button (_). Expected: the window disappears and is not on the taskbar. Right-click the Jarvis tray icon > Open settings. Expected: the window comes back.
7. Switch it off, click Save, and minimize again. Expected: the window goes to the taskbar like a normal window.

## 23. Jamaican voice from Gemini (online)
Added: 2026-12-02
Needs internet and a Gemini key. No graphics card needed.
1. Settings > Personality: "Jamaican (light Patois)". Voice: pick "jamaican-gemini". Click Save.
2. Say: "Hey Jarvis, what's the weather like, and should I bring a jacket?" Expected: a clean, natural Jamaican-accented voice (no buzz) starts within about 3 seconds and reads the whole reply.
3. Ask 3 more questions. Expected: each reply is spoken in the same voice without long gaps between sentences.
4. Unplug the internet (or turn Wi-Fi off) and ask: "Hey Jarvis, what time is it?" Expected: Jarvis still answers out loud in the local Jamaican voice (or says it's offline), it doesn't go silent or freeze.
5. Put the voice back to what you like and Save.


## 24. Jumpscares on a linked PC
Added: 2026-12-02
You need: two Windows PCs with Jarvis, already paired (test 1, steps 1-3). PC A gets pranked, PC B sends. Have a picture ready on PC B (a normal photo, and if you can, a PNG with a see-through background) and a short sound (MP3 or WAV). No graphics card needed.
1. On PC B: Settings > Linked PCs, scroll to "Send a jumpscare". Pick PC A under "Send to", click "Choose picture..." and pick the photo, click "Send jumpscare". Expected: PC B says PC A doesn't allow that (jumpscares are off until PC A turns them on).
2. On PC A: under Paired PCs, switch on "Jumpscares" for PC B. Expected: "Biggest size allowed" (Medium) and "Sound volume limit" (40 %) appear under it.
3. On PC B: click "Preview here". Expected: the picture pops up on PC B itself, smooth rounded edges, partly see-through, and fades out after about 4 seconds.
4. On PC B: choose the sound too, set Size to "Fit to screen", click "Send jumpscare". Expected: on PC A the picture pops up instantly with the sound, at Medium size (PC A's limit), partly see-through. PC B says "Sent to <PC A>."
5. On PC A: set "Biggest size allowed" to "Fit to screen". Wait 30 seconds, then send again from PC B. Expected: the picture fills PC A's screen as far as it fits, without being stretched.
6. Try sending again within 30 seconds. Expected: PC B says to wait a few seconds.
7. On PC A, open a game or app in borderless/windowed mode. Send again from PC B, and while it shows, click on it on PC A. Expected: the click goes through to the game (the picture doesn't close or take focus). Press Esc. Expected: the picture fades out straight away.
8. Send the PNG with a see-through background, size Small. Expected: on PC A it appears small in the top-right corner, and its see-through parts show the screen behind it (no box around it).
9. On PC A, set "Sound volume limit" to 0 %, send with the sound. Expected: the picture shows with no sound. Then try 100 % (careful with headphones). Expected: louder than at 40 %.
10. On PC A, right-click the tray icon and click Mute mic, then send. Expected: PC B says PC A has its microphone muted; nothing pops up. Unmute afterwards.
11. On PC A, switch "Jumpscares" off for PC B. Expected: sending is refused again, as in step 1.

## 25. Saved scares, voice and drag-and-drop
Added: 2026-12-03
You need: the two paired PCs from test 24, with Jumpscares on for PC B on PC A. No graphics card needed.
1. On PC B: Settings > Linked PCs, under Paired PCs, type a name you can say for PC A in "Call it" (for example "Carsen") and press Enter. Expected: "Saved."
2. Drag a picture from File Explorer onto the "Send a jumpscare" box. Expected: the "Add a scare" form opens with the picture and a name taken from the file. Drag a sound onto the open form. Expected: the sound's name appears next to "Sound".
3. Change the name to "Foxy", click "Save scare". Expected: Foxy appears in the list with its picture. Add a second scare called "Ghost" with "+ Add a scare..." (no dragging).
4. Click the star next to Ghost. Expected: it turns gold and Ghost moves to the top.
5. Click Preview on Foxy. Expected: it pops up on PC B itself. Click Edit on Foxy, change the size to Small, click "Save changes". Expected: the list shows "Small".
6. Say on PC B: "Hey Jarvis, jumpscare Carsen with Foxy." Expected: Foxy pops up on PC A, and Jarvis says it sent Foxy to Carsen.
7. Wait 30 seconds. Say: "Hey Jarvis, scare Carsen with a random favourite." Expected: Ghost pops up on PC A (the only favourite).
8. Say: "Hey Jarvis, which scares do I have?" Expected: Jarvis lists Ghost and Foxy.
9. Say: "Hey Jarvis, jumpscare Carsen with Freddy." Expected: Jarvis says there's no scare called Freddy and names the saved ones. Nothing pops up.
10. Close Jarvis on PC B and start it again. Expected: Foxy and Ghost are still in the list (even if you moved or deleted the original files).
11. Click Delete on Foxy and confirm. Expected: it's gone from the list.
