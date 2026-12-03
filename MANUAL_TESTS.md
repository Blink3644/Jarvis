# Tests to run on a real PC

For version: 0.1.10

GitHub already runs the automated tests for every change. This list is only the things a computer can't
check by itself: talking to Jarvis, listening to it, clicking around the settings, or using two PCs.
Anyone can do these. You don't need to be a programmer.

Start with test 1, the self-check. Jarvis checks most things by itself in about 2 minutes (keys, sign-ins,
voices, wake word, mic, and pictures of every screen), so the other tests only cover what it can't.

How to do a test:
- Do the steps in order. Words in quotes are what you say out loud, for example "Hey Jarvis, what time is it?"
- Each step says what should happen. If it does, the step passed.
- If something goes wrong: open Settings, go to About, click "Open logs folder", open jarvis.log, and copy
  the last 30 or so lines. Send them to the Jarvis owner with the test number and the step that failed.
  Never send your API keys or passwords.
- When a whole test passes, tell the owner. They take it off this list. If only some steps pass, say which
  ones, and they take those steps off.

In this app: open Settings and click the "?" button at the bottom left to see this list.

## 1. Self-check and sending results (start here)
Added: 2026-12-03 (Send feedback steps from 2026-12-01)
No graphics card needed. For step 6 you need a free GitHub account (github.com/signup).
1. Open Settings and click the "?" at the bottom left (or Settings > About > "Show tests to run"). Expected: this list opens with a "Self-check" box at the top.
2. Click "Run self-check" and don't touch anything until the button says "Run again" (about 2 minutes; Settings windows flash past while it draws every page). Expected: each line gets a green tick (works), an orange "!" (needs a look, with what to do) or a grey dash (not set up, skipped). Nothing freezes or crashes.
3. Click "Copy results" and paste into Notepad. Expected: one line per check, with no API keys, no email address and not your Windows user name. Send these lines to the owner, even if everything is green.
4. Click "See pictures". Expected: a folder opens with popup_looks.png and one settings_... picture per settings theme (you use them in tests 2 and 3).
5. In the Jarvis folder, double-click selfcheck.bat (Jarvis can keep running). Expected: the same checks print in a black window ("Linked PCs" says it's only checked from the Tests window) and it ends with "Press any key".
6. Open Settings and click "Send feedback" at the bottom left. Expected: a "Send feedback" window with a Type list, a text box and the last lines of the log, which show no keys, no email addresses and [YOU] instead of your Windows user name. Click "Open on GitHub" with the text box empty. Expected: "Write a few words first." and nothing opens.
7. Type "This is a test of the feedback button, please close it" and click "Open on GitHub". Expected: your browser opens a new issue on the Jarvis page with your words, the version line and the log lines filled in. Press "Create". Expected: the issue has the "feedback" label.
8. Back in the window, untick "Include the last lines of the log", click "Copy" and paste into Notepad. Expected: your words and the version line, no log lines. Right-click the Jarvis tray icon. Expected: a "Send feedback..." item that opens the same window.

## 2. Settings window tour
Added: 2026-12-03 (combines the old tests 12, 14, 15, 17 and 22)
No graphics card needed. About 10 minutes. The self-check already opened every page in every theme and looked for cut-off text.
1. From test 1's pictures, open each settings_... picture and zoom in. Expected: every page is there from top to bottom and readable. Nothing overlaps or is cut off. The badge at the top left, the box corners and Waveform's bars have smooth edges (no jagged or blocky pixels). Grey "Hardware:" lines sit under "Use graphics card for speech", the OBS section and About's "What your PC needs".
2. Open Settings. Expected: the sidebar has "JARVIS" and "WHAT JARVIS CAN DO" headings, then About, and Minecraft greyed out. Type "graphics" in "Search settings". Expected: it jumps to a page with a hardware line. Type "screenshot". Expected: it jumps to Screen & audio and lights up the matching lines.
3. On Voice, rest the mouse on "Microphone" for a second. Expected: a small box describes it. Click the "?" next to the sensitivity slider. Expected: a dark window in the same style explains it; OK closes it.
4. General: switch on "Start Jarvis when Windows starts", click Cancel, open Settings again. Expected: it's back to how it was. Switch on "Minimize to the tray instead of the taskbar", click Save, then the window's minimize button (_). Expected: the window disappears and isn't on the taskbar. Right-click the tray icon > Open settings. Expected: it comes back. Switch it off again and Save.
5. AI: add OpenAI, type anything in the Gemini key box, click "Move up" on OpenAI. Expected: the list redraws in the new order and what you typed is still there. Click Cancel.
6. Stay on the Voice page while talking. Look > "Look of this settings window": pick Tactical and click Save. Expected: the window changes straight away, stays on the same page, and the mic level bar on Voice still moves. Click the "?" at the bottom left and a "?" next to a setting. Expected: both windows use the Tactical colours.
7. About > Check for updates. If an update shows, click Update. Expected: a "Yes / No" window in the same style asks first. Click No.
8. Put the theme back to "Jarvis (standard)" and Save. Expected: the normal look is back straight away. Switch Windows between Light and Dark (Windows Settings > Personalization > Colors) and open Jarvis Settings. Expected: readable in both.

## 3. Pop-up panel tour
Added: 2026-12-03 (combines the old tests 16, 19 and 10 steps 1, 3 and 4)
No graphics card needed. About 10 minutes.
1. From test 1's pictures, open popup_looks.png and zoom in. Expected: 7 looks (Arc Reactor, Holo Glass, Tactical, Waveform, Orbit, Neon, Minimal), each in 5 states. Corners and glows are smooth, and you see the background through the corners, around the glows and between Orbit's ring and its bubble (no black boxes).
2. Settings > Look: pick Neon and click "Preview". Expected: the pop-up shows it for about 6 seconds with moving parts, then goes away. Nothing is saved.
3. Pick Orbit, Save, and say "Hey Jarvis, tell me a long story about a dragon." Expected: the header goes LISTENING (green), THINKING (amber), SPEAKING. The rings turn smoothly with no jumps, and speed up or slow down gently. Repeat with Arc Reactor. Expected: the little lines round the reactor jump with the voice.
4. Right-click the tray icon > "Move on-screen panel". Expected: a bright outline, MOVE MODE and "Drag me where you want me". Point at the left or right edge. Expected: a left-right arrow. Drag each edge outwards. Expected: it widens smoothly, the text re-wraps, the other edge stays put, and it stops at a maximum and a minimum width. Drag the middle. Expected: it moves.
5. Double-click the panel. Expected: the hint goes away, the tray item is no longer ticked, and clicks go through the panel again.
6. Quit Jarvis from the tray, start it again and say "Hey Jarvis, what time is it?". Expected: the panel is where you left it, at the same width. Switch to another look and Save. Expected: that look has its own normal width.
7. Look > "Side of the panel the orb sits on": Right, click Preview. Expected: the orb is on the right. Save and ask something. Expected: the same in that look.
8. Play a game in borderless or windowed mode with the panel showing. Expected: no noticeable frame rate drop, and you can click through the panel. If Windows display scaling is above 100%, the panel's text is sharp, not blurry.

## 4. Talking to Jarvis every day
Added: 2026-12-03 (combines the old tests 6, 7, 8 and 10 steps 2 and 5)
No graphics card needed. About 5 minutes.
1. Say "Hey Jarvis, what's the weather today?" then "Hey Jarvis, copy that." Paste (Ctrl+V) into Notepad. Expected: the weather answer. Say "Hey Jarvis, copy the word banana to my clipboard." Expected: pasting gives "banana".
2. Settings > Memory & privacy: switch on "Learn about me" and Save. Say "Hey Jarvis, my favourite food is lasagne." then "Hey Jarvis, that's all, thanks." Wait a minute. Expected: under "What Jarvis knows" a lasagne fact is listed. Edit it, Save, then delete it. Expected: both stick after closing and reopening Settings.
3. Start a game and say "Hey Jarvis, in this game I always play as a mage." End the conversation and wait a minute. Expected: the new fact shows that game's name. Say "Hey Jarvis, what do you know about me?" Expected: it lists the facts. Say "forget everything you know about me" and "yes". Expected: the list is empty.
4. Only if Spotify is connected: close Spotify and say "Hey Jarvis, play some music on Spotify." Expected: "Opening Spotify, one moment." and music within about 10 seconds.
5. Right-click the tray icon. Expected: thin lines under "Jarvis <version>" and above "Quit". Click "Mute mic", then point at the icon. Expected: the hover text says "Jarvis ... - mic muted". Click "Mute mic" again to unmute.
6. Settings > General: switch on "Start Jarvis when Windows starts", Save, restart the PC. Expected: Jarvis starts by itself. Switch it off afterwards if you don't want that.

## 5. Calendar, ClickUp and reminders
Added: 2026-12-03 (combines the old tests 2, 3 and 5)
You need: a Google account and/or a ClickUp account (skip the parts you don't use). About 30 minutes the first time. Once they're set up, the self-check confirms each run that they're still connected.
1. Before setting anything up, say "Hey Jarvis, what's on my calendar today?" Expected: it says it can't check your calendar, and nothing crashes.
2. Calendar: Settings > Integrations > "Setup guide", follow it (about 10 minutes), Save. Expected: "Connected." Say "Hey Jarvis, what's on my calendar today?" Expected: today's events, or the day is clear.
3. Say "Hey Jarvis, add dentist to my calendar tomorrow at 3pm." Expected: it reads back the day and time and asks first. Say "yes". Expected: it appears in Google Calendar at 3 pm. Ask for another and say "no". Expected: nothing is added.
4. ClickUp: in ClickUp click your avatar > Settings > Apps > API Token > Generate > Copy. Paste it in Settings > Integrations > ClickUp, click Connect, pick a list, Save. Say "Hey Jarvis, what are my ClickUp tasks?" Expected: your open tasks, soonest due first. Say "Hey Jarvis, add a ClickUp task to call the bank on Friday" and "yes". Expected: it appears in your list, due Friday.
5. Switch on both heads-ups (Calendar 10 minutes, ClickUp 30 minutes) and Save. Make a calendar event starting in 15 minutes, a ClickUp task due today at a time 20 minutes away, and one due today with no time. Expected: within 5 minutes Jarvis says each "Heads up" once, and nothing for the task without a time.
6. General: "Greeting at startup" = "Daily brief", Save, quit and start Jarvis. Expected: greeting, weather, today's events and tasks due today. Switch on "Morning brief" set 2 minutes from now, Save. Expected: at that time it says the same brief. Switch it off, Save, and say "Hey Jarvis, give me my morning brief." Expected: it still gives it.
7. Say "Hey Jarvis, remind me to stretch in 2 minutes." Expected: the reminder after 2 minutes. Say "Hey Jarvis, remind me to check the oven in 5 minutes", quit Jarvis, wait 6 minutes, start it. Expected: "While I was off..." and the reminder.

## 6. Jamaican voices
Added: 2026-12-03 (combines the old tests 13 and 23)
Runs on the CPU: no graphics card needed. Be online the first time (it downloads about 115 MB). The self-check tells you when the voice is downloaded and can speak.
1. Settings > Personality: "Jamaican (light Patois)", voice "jamaican", Save. Say "Hey Jarvis, set a timer for 10 minutes." Expected: on screen, easy light Patois in normal spelling (like "Wah gwaan, boss!"), and a Jamaican-accented voice that starts within about 3 seconds. Tell the owner any words that were hard to understand.
2. Say "Hey Jarvis, set the volume to 40 and take a screenshot." then "Hey Jarvis, remember my keys are in the car." three times. Expected: "40", "volume", "screenshot" and "remember" are clear, and "remember" may sound a little different each time (on purpose).
3. Say "Hey Jarvis, what's the weather like, and is it going to rain?" Expected: a short breath-like pause at the comma, a lively voice (pitch goes up and down), no louder than the British voice.
4. Pick the voice "jamaican-gemini" and Save. Ask 3 questions. Expected: a clean, natural Jamaican voice with no buzz, starting within about 3 seconds, with no long gaps between sentences.
5. Turn Wi-Fi off and ask "Hey Jarvis, what time is it?" Expected: it still answers out loud in the local Jamaican voice (or says it's offline), and doesn't freeze. Put Personality back to "Butler" and the voice to "en-GB-RyanNeural", and Save.

## 7. A new friend's first start
Added: 2026-12-03 (combines the old tests 20 and 21)
No graphics card needed, except "Better hearing" in step 6. About 15 minutes.
1. Note your Gemini key somewhere safe, remove it in Settings > AI (or use a second PC), quit and start Jarvis. Expected: "Welcome to Jarvis", "Hi, I'm Jarvis." and "Step 1 of 4". Type a name, pick a personality and how it replies, click Next.
2. Click Next with no key. Expected: an orange line says to paste the key first. "Get a free key" opens Google's key page. Paste your key, click Test. Expected: a green line says it works. Click Next.
3. Go Back and click "Use a different AI instead". Expected: a list of AI services, "Get a key", a key box, a Model box and a note that web search and "listen to this" need Gemini (Ollama also says it needs a strong PC). Click "Use Google Gemini" to go back and Next.
4. Step 3: pick your mic and talk. Expected: the bar moves. Click "Try Hey Jarvis" and say it. Expected: after about 10 seconds, a score and "Good". Step 4: type your city, keep "Show me the extra features next" on, click Finish.
5. Expected: "What else can I do for you?" opens with Everyday, Gaming, Personal and Advanced groups, and every row has a tag: Any PC, Graphics card or Internet. Rest the mouse on a row. Expected: exactly one small box explains it. Click Next with nothing ticked. Expected: an orange line asks you to tick one.
6. Tick Morning brief, Spotify and Better hearing ("Next (3 picked)"). Type "whenever" as the brief time and click Next. Expected: an orange line asks for a time like 07:30. Type 07:30, Next, Next. At Better hearing click "Check my PC". Expected: it names your graphics card and says whether it should work.
7. Click Save on the summary. Expected: Settings opens on Integrations (to sign in to Spotify), Morning brief is on at 07:30 on General, and Voice has the graphics card speech on. Say "Hey Jarvis, what time is it?" Expected: it answers, and Settings shows the name, personality, mic and city you picked.
8. Open the guide again from Settings > General > "Extra features guide...". Untick Morning brief. Expected: it says "turning off" in orange; after Save it's off. Then remove the key again, restart, and click "Set up later". Expected: the guide closes and Settings opens. Put your key back.

## 8. Two PCs: linking, intercom and jumpscares
Added: 2026-12-03 (combines the old tests 1, 24 and 25)
You need: two Windows PCs with Jarvis on the same home network (PC A gets pranked, PC B sends), a picture (a photo, and if you can a PNG with a see-through background) and a short sound (MP3 or WAV) on PC B. No graphics card needed. About 20 minutes. Run the self-check on both PCs at the end: "Linked PCs" should be green.
1. On both PCs: Settings > Linked PCs, switch on "Let other Jarvis PCs on my home network find this one", give the PC an easy name, Save. If Windows Firewall asks, tick "Private networks" only and Allow. Expected: the status says the link is on.
2. On PC A click "Pair a new PC (show a code)". On PC B, type the code next to PC A under "Jarvis PCs found on your network" and click Pair (or use "Pair by address"). Expected: both say paired and show the same 4 words. On PC B, type a name for PC A in "Call it" (for example "Carsen") and press Enter. Expected: "Saved."
3. On PC B say "Hey Jarvis, is Carsen on?" Expected: it says it is. Say "Hey Jarvis, tell Carsen dinner's ready." Expected: PC A says and shows "Message from <PC B>: dinner's ready." Right-click the tray icon on each PC. Expected: a "Linked PCs" menu lists the other PC.
4. On PC A switch off "Intercom" for PC B and repeat the message. Expected: PC B says PC A doesn't allow that. Switch it back on. On PC A click tray > Mute mic and repeat. Expected: PC B says PC A's mic is muted. Unmute.
5. On PC B, drag the photo from File Explorer onto "Send a jumpscare". Expected: the "Add a scare" form opens with the picture and a name. Drag the sound onto it, rename it "Foxy", click "Save scare". Add a second one called "Ghost" with "+ Add a scare..." and click its star. Expected: Ghost turns gold and moves to the top.
6. Under "Send to" pick PC A and Foxy, and click Send. Expected: PC B says PC A doesn't allow that (jumpscares start off). On PC A switch on "Jumpscares" for PC B. Expected: "Biggest size allowed" (Medium) and "Sound volume limit" (40 %) appear.
7. On PC B click Preview on Foxy. Expected: it pops up on PC B, smooth rounded edges, partly see-through, fading out after about 4 seconds. Set Foxy's size to "Fit to screen" (Edit > Save changes) and send it. Expected: on PC A it pops up instantly with the sound, at Medium (PC A's limit). Send again straight away. Expected: PC B says to wait a few seconds.
8. On PC A set "Biggest size allowed" to "Fit to screen" and open a game or app in borderless/windowed mode. After 30 seconds say on PC B "Hey Jarvis, jumpscare Carsen with Foxy." Expected: it fills PC A's screen without stretching. Click on it on PC A. Expected: the click goes to the game. Press Esc. Expected: it fades out straight away.
9. Add the see-through PNG as a scare, size Small, and send it. Expected: small in PC A's top-right corner, with no box around it. On PC A set the volume limit to 0 % and send Foxy. Expected: no sound. At 100 % (careful with headphones). Expected: louder than at 40 %.
10. Say on PC B "Hey Jarvis, scare Carsen with a random favourite." Expected: Ghost. "Hey Jarvis, which scares do I have?" Expected: it lists them. "Hey Jarvis, jumpscare Carsen with Freddy." Expected: no scare called Freddy, it names the saved ones, nothing pops up.
11. Restart Jarvis on PC B. Expected: the scares are still listed (even if you moved the original files). Delete Foxy and confirm. Expected: it's gone. On PC A switch "Jumpscares" off for PC B. Expected: sending is refused again.
12. On PC A click Remove next to PC B. On PC B say "Hey Jarvis, is Carsen on?" Expected: PC B says PC A removed the link.

## 9. Other AI services and Live voice mode
Added: 2026-12-03 (combines the old tests 4 and 11)
You need: an OpenAI or Anthropic key for steps 1 and 2 (Groq is already confirmed). The self-check already tests every key you've added. A free Gemini key may have no Live quota; then step 4's message is the expected result.
1. Settings > AI: add the service, paste the key, click "Test key" (a list of models), move it to the top with "Move up", Save. Say "Hey Jarvis, what's the capital of Japan?" Expected: a correct answer.
2. Say "Hey Jarvis, look at my screen, what do you see?" Expected: it describes the screen. Move Gemini back to the top and Save.
3. Settings > Voice: switch on "Live voice mode", Save. Say "Hey Jarvis" and then "What's the weather like today?" Expected: a natural spoken answer, faster than normal.
4. If Jarvis says Live mode is out of quota instead, check it still answers the normal way, then skip to step 6.
5. Ask a follow-up without "Hey Jarvis". Expected: it answers. Say "Set a timer for one minute." Expected: it goes off after a minute. Talk over it while it speaks. Expected: it stops and listens. Stay quiet for 20 seconds. Expected: "Hey Jarvis" is needed again.
6. Switch "Live voice mode" off and click Save. Expected: Jarvis answers the normal way again.

## 10. Custom wake word (optional, about an hour)
Added: 2026-11-17
You need: about an hour, and a Google account for the free online notebook. No graphics card needed on your PC.
1. Settings > Voice: click "Train a custom wake word (advanced)..." and follow the steps in that window to train and import your own word.
2. Pick it in the "Wake word" list and click Save. Expected: saying your word wakes Jarvis, and "Hey Jarvis" no longer does. The self-check's Wake word line says it's skipped (it can only check "Hey Jarvis").
3. Set the list back to "Hey Jarvis" and click Save. Expected: "Hey Jarvis" works again.
