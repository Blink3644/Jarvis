# Tests to run on a real PC

For version: 0.1.11

GitHub already tests the code for every change. This list is only what a computer can't check by itself:
talking to Jarvis, listening to it, clicking around, or using two PCs. You don't need to be a programmer.

Start with test 1, the self-check: Jarvis checks most things by itself in about 2 minutes, so the other
tests only cover what it can't.

How to do a test:
- Do the steps in order. Words in quotes are what you say out loud.
- Each step says what you should see or hear ("Expected"). If you do, the step passed.
- Steps marked "Extra" are in a drop-down. Do them if you have time.
- When you finish a test, tap Passed, Mixed or Failed in the Tests window. For Mixed or Failed, say which
  step went wrong and send it to the owner. Never send API keys or passwords.

In this app: open Settings and click the "?" at the bottom left to see this list.

## 1. Self-check and sending results
Added: 2026-12-03
Time: about 5 minutes
No graphics card needed.
For step 5 you need a free GitHub account (github.com/signup). Without one, use "Copy instead" and send the text to the owner yourself.
The self-check changes nothing and uses no AI requests. Settings windows flash past while it takes pictures of every page.
1. In this window, click "Run self-check" and wait until the button says "Run again" (about 2 minutes). Expected: one line says how it went, with green ticks for what works.
2. If anything has an orange "!", open it. Expected: it says what to do to fix it.
3. Click "See pictures". Expected: a folder with a picture of the pop-ups and one per settings theme.
4. Double-click selfcheck.bat in the Jarvis folder. Expected: the same checks in a black window, ending with "Press any key".
5. Tap "Passed" on this test, then "Send all my results" at the bottom, and press Create on GitHub. Expected: a new issue with your results and the "feedback" label.
6. Close this window and open it again. Expected: test 1 still shows "Passed" with today's date, and the next test is open.
7. Extra: tap "Mixed" on another test. Expected: a "What went wrong?" box with a Step menu and a text box. Tap the orange "Mixed" pill to take it back.
8. Extra: click "Copy results" in the self-check and paste into Notepad. Expected: no API keys, emails or your Windows user name.
9. Extra: click "Send feedback" at the bottom left of Settings and click "Open on GitHub" with the box empty. Expected: "Write a few words first."
10. Extra: right-click the tray icon. Expected: a "Send feedback..." item that opens the same window.

## 2. Settings window tour
Added: 2026-12-03 (was tests 12, 14, 15, 17 and 22)
Time: about 10 minutes
No graphics card needed.
The self-check already opened every page in every theme and looked for text that's cut off. This test covers what it can't: how things look up close, and clicking.
1. Open each settings picture from "See pictures" and zoom in. Expected: every page is readable, nothing overlaps or is cut off, and edges are smooth (no jagged pixels).
2. Type "screenshot" in "Search settings". Expected: it jumps to Screen & audio and highlights the matching lines.
3. On Voice, rest the mouse on "Microphone" for a second. Expected: a small box explains it.
4. Click the "?" next to the sensitivity slider. Expected: a dark box explains it, and OK closes it.
5. General: switch on "Minimize to the tray", click Save, then click the window's minimize button (_). Expected: the window disappears from the taskbar.
6. Right-click the tray icon > Open settings. Expected: the window comes back. Switch "Minimize to the tray" off again and Save.
7. Look > "Look of this settings window": pick Tactical and click Save. Expected: the window changes straight away and stays on the same page.
8. Click a "?" next to a setting. Expected: the box uses the Tactical colours too.
9. Put the theme back to "Jarvis (standard)" and Save. Expected: the normal look is back.
10. Extra: change the theme while on the Voice page and talking. Expected: after Save, the mic level bar still moves.
11. Extra: AI page: add OpenAI, type in the Gemini key box, click "Move up" on OpenAI. Expected: what you typed is still there. Click Cancel.
12. Extra: About > Check for updates, and if an update shows, click Update. Expected: a Yes / No box asks first. Click No.
13. Extra: switch Windows between Light and Dark mode and open Settings. Expected: readable in both.

## 3. Pop-up panel tour
Added: 2026-12-03 (was tests 16, 19 and 10)
Time: about 10 minutes
No graphics card needed.
1. Open popup_looks.png from "See pictures" and zoom in. Expected: smooth corners and glows, and no black boxes around them.
2. Settings > Look: pick Orbit, click Save, and say "Hey Jarvis, tell me a long story about a dragon." Expected: green LISTENING, amber THINKING, then SPEAKING, and the rings turn smoothly.
3. Right-click the tray icon > "Move on-screen panel". Expected: a bright outline and "MOVE MODE".
4. Drag the right edge of the panel outwards. Expected: it gets wider smoothly and the text re-wraps.
5. Drag the middle of the panel, then double-click it. Expected: it moves, then the outline goes away.
6. Quit Jarvis from the tray, start it again, and say "Hey Jarvis, what time is it?" Expected: the panel is where you left it, at the same width.
7. Play a game in borderless or windowed mode with the panel showing. Expected: no frame rate drop, and clicks go through the panel to the game.
8. Extra: Settings > Look: pick Neon and click "Preview". Expected: the pop-up shows for about 6 seconds, and nothing is saved.
9. Extra: set "Side of the panel the orb sits on" to Right and Save. Expected: the orb is on the right in every look.
10. Extra: switch to another look and Save. Expected: it has its own normal width.
11. Extra: with Windows display scaling above 100%, look at the panel. Expected: sharp text, not blurry.

## 4. Talking to Jarvis every day
Added: 2026-12-03 (was tests 6, 7, 8 and 10)
Time: about 5 minutes
No graphics card needed.
Step 4 needs Spotify connected in Settings > Integrations. Skip it if you don't use Spotify.
1. Say "Hey Jarvis, what's the weather today?" then "Hey Jarvis, copy that." Paste (Ctrl+V) into Notepad. Expected: the weather answer is pasted.
2. Settings > Memory & privacy: switch on "Learn about me" and Save. Say "Hey Jarvis, my favourite food is lasagne." and wait a minute. Expected: a lasagne fact appears under "What Jarvis knows".
3. Say "Hey Jarvis, forget everything you know about me" and then "yes". Expected: the list is empty.
4. Close Spotify and say "Hey Jarvis, play some music on Spotify." Expected: music starts within about 10 seconds.
5. Right-click the tray icon and click "Mute mic", then point at the icon. Expected: the hover text says "mic muted". Click "Mute mic" again.
6. Settings > General: switch on "Start Jarvis when Windows starts", Save, and restart the PC. Expected: Jarvis starts by itself.
7. Extra: start a game and say "Hey Jarvis, in this game I always play as a mage." Wait a minute. Expected: the new fact shows the game's name.
8. Extra: under "What Jarvis knows", edit a fact, Save, then delete it. Expected: both stick after reopening Settings.

## 5. Calendar, ClickUp and reminders
Added: 2026-12-03 (was tests 2, 3 and 5)
Time: about 30 minutes the first time
You need a Google account and/or a ClickUp account. Skip the parts you don't use.
Setting them up: Settings > Integrations > "Setup guide" for Google Calendar (about 10 minutes). For ClickUp: in ClickUp click your avatar > Settings > Apps > API Token > Generate > Copy, then paste it in Settings > Integrations and click Connect.
Once they're set up, the self-check tells you each time whether they're still connected.
1. Set up Calendar and/or ClickUp (see More info). Expected: "Connected."
2. Say "Hey Jarvis, what's on my calendar today?" Expected: today's events, or that the day is clear.
3. Say "Hey Jarvis, add dentist to my calendar tomorrow at 3pm" and then "yes". Expected: it appears in Google Calendar at 3 pm.
4. Say "Hey Jarvis, add a ClickUp task to call the bank on Friday" and then "yes". Expected: it appears in ClickUp, due Friday.
5. Switch on the Calendar heads-up (10 minutes) and Save. Make an event that starts in 15 minutes. Expected: within 5 minutes, Jarvis says it's about to start.
6. Say "Hey Jarvis, give me my morning brief." Expected: a greeting, the weather, and today's events and tasks.
7. Say "Hey Jarvis, remind me to check the oven in 5 minutes", quit Jarvis, wait 6 minutes and start it. Expected: "While I was off..." and the reminder.
8. Extra: before setting anything up, ask "Hey Jarvis, what's on my calendar today?" Expected: it says it can't check, and nothing crashes.
9. Extra: ask for another calendar event and say "no". Expected: nothing is added.
10. Extra: switch on the ClickUp heads-up (30 minutes). Make one task due in 20 minutes and one due today with no time. Expected: a heads-up for the first only.
11. Extra: switch on "Morning brief" set 2 minutes from now and Save. Expected: Jarvis says the brief at that time.

## 6. Jamaican voices
Added: 2026-12-03 (was tests 13 and 23)
Time: about 10 minutes
Runs on the CPU: no graphics card needed. The first time, it downloads about 115 MB, so be online. The self-check tells you when the voice is ready.
1. Settings: Personality "Jamaican (light Patois)", voice "jamaican", Save. Say "Hey Jarvis, set a timer for 10 minutes." Expected: a Jamaican voice that starts within about 3 seconds.
2. Say "Hey Jarvis, set the volume to 40 and take a screenshot." Expected: "40", "volume" and "screenshot" are easy to understand.
3. Say "Hey Jarvis, what's the weather like, and is it going to rain?" Expected: a short pause at the comma, and it sounds lively, not flat.
4. Pick the voice "jamaican-gemini", Save, and ask 2 questions. Expected: a clean, natural voice with no buzz and no long gaps.
5. Turn Wi-Fi off and ask "Hey Jarvis, what time is it?" Expected: it still answers out loud. Put the personality and voice back afterwards.

## 7. A new friend's first start
Added: 2026-12-03 (was tests 20 and 21)
Time: about 15 minutes
No graphics card needed, except "Better hearing" in step 5.
To start the guide: write your Gemini key down somewhere safe, remove it in Settings > AI, then quit and start Jarvis. Or use a second PC.
1. Start Jarvis with no key saved (see More info). Expected: "Welcome to Jarvis" and "Step 1 of 4".
2. Fill in step 1, then click Next on step 2 with no key. Expected: an orange line asks for the key.
3. Paste your key and click Test. Expected: a green line says it works.
4. Step 3: click "Try Hey Jarvis" and say it. Expected: after about 10 seconds, a score and "Good". Finish step 4.
5. In "What else can I do for you?", tick Morning brief and Better hearing, then click "Check my PC" on Better hearing. Expected: it names your graphics card.
6. Click Save at the end. Expected: Settings shows what you picked, and "Hey Jarvis, what time is it?" works.
7. Extra: on step 2, click "Use a different AI instead". Expected: a list of AI services and a note that web search needs Gemini.
8. Extra: rest the mouse on a row in "What else can I do for you?". Expected: exactly one small box explains it.
9. Extra: type "whenever" as the morning brief time and click Next. Expected: an orange line asks for a time like 07:30.
10. Extra: open the guide again (Settings > General > "Extra features guide...") and untick Morning brief. Expected: it says "turning off", and after Save it's off.
11. Extra: remove the key again, restart, and click "Set up later". Expected: Settings opens. Put your key back.

## 8. Two PCs: linking, intercom and jumpscares
Added: 2026-12-03 (was tests 1, 24 and 25)
Time: about 20 minutes
You need two Windows PCs with Jarvis on the same home network. PC A gets pranked; PC B sends. On PC B, have a picture and a short sound (MP3 or WAV) ready. No graphics card needed.
If Windows Firewall asks about Python, tick "Private networks" only and click Allow.
Run the self-check on both PCs at the end: "Linked PCs" should be green.
1. On both PCs: Settings > Linked PCs, switch on "Let other Jarvis PCs... find this one", and Save. Expected: it says the link is on.
2. On PC A, click "Pair a new PC". On PC B, type the code next to PC A and click Pair. Expected: both PCs show the same 4 words.
3. On PC B, type a name for PC A in "Call it" (like "Carsen"). Say "Hey Jarvis, tell Carsen dinner's ready." Expected: PC A says the message.
4. On PC B, drag the picture onto "Send a jumpscare", add the sound, name it "Foxy" and click "Save scare". Expected: Foxy is in the list.
5. On PC A, switch on "Jumpscares" for PC B. On PC B, say "Hey Jarvis, jumpscare Carsen with Foxy." Expected: Foxy pops up on PC A with the sound.
6. On PC A, click on the picture while a game is open. Expected: the click goes to the game, and Esc closes the picture.
7. Say "Hey Jarvis, jumpscare Carsen with Freddy." Expected: Jarvis says there's no scare called Freddy, and nothing pops up.
8. On PC A, click Remove next to PC B. On PC B, say "Hey Jarvis, is Carsen on?" Expected: PC A removed the link.
9. Extra: on PC A, switch off "Intercom" for PC B and repeat step 3. Expected: PC B says PC A doesn't allow that.
10. Extra: on PC A, click tray > Mute mic and repeat step 3. Expected: PC B says PC A's mic is muted. Unmute afterwards.
11. Extra: send Foxy twice in a row. Expected: the second time, PC B says to wait a few seconds.
12. Extra: on PC A, set "Sound volume limit" to 0 % and send Foxy. Expected: no sound.
13. Extra: on PC A, set "Biggest size allowed" to "Fit to screen" and send a scare set to "Fit to screen". Expected: it fills the screen without stretching.
14. Extra: add a see-through PNG as a scare, size Small, and send it. Expected: small, top-right, with no box around it.
15. Extra: star a scare and say "Hey Jarvis, scare Carsen with a random favourite." Expected: the starred one pops up.
16. Extra: say "Hey Jarvis, which scares do I have?" Expected: it lists them.
17. Extra: restart Jarvis on PC B. Expected: the saved scares are still there. Delete one. Expected: it's gone.

## 9. Other AI services and Live voice mode
Added: 2026-12-03 (was tests 4 and 11)
Time: about 10 minutes
Steps 1 and 2 need an OpenAI or Anthropic key (Groq is already confirmed). The self-check already tests every key you've added.
A free Gemini key may have no Live quota. If Jarvis says that in step 3, that's fine: check that it still answers the normal way.
1. Settings > AI: add the service, paste the key, move it to the top, and Save. Say "Hey Jarvis, what's the capital of Japan?" Expected: a correct answer.
2. Say "Hey Jarvis, look at my screen, what do you see?" Expected: it describes the screen. Move Gemini back to the top.
3. Settings > Voice: switch on "Live voice mode" and Save. Say "Hey Jarvis, what's the weather like today?" Expected: a natural, faster answer.
4. Talk over it while it speaks. Expected: it stops and listens. Switch Live mode off afterwards.
5. Extra: in Live mode, ask a follow-up without "Hey Jarvis". Expected: it answers.
6. Extra: in Live mode, say "Set a timer for one minute." Expected: it goes off after a minute.
7. Extra: stay quiet for 20 seconds in Live mode. Expected: "Hey Jarvis" is needed again.

## 10. Custom wake word (optional)
Added: 2026-11-17
Time: about an hour
You need a Google account for the free online notebook. No graphics card needed on your PC.
1. Settings > Voice: click "Train a custom wake word (advanced)..." and follow the steps. Expected: your word appears in the "Wake word" list.
2. Pick it and Save. Expected: your word wakes Jarvis and "Hey Jarvis" doesn't. Set it back to "Hey Jarvis" afterwards.
