# Tests to run on a real PC

For version: 0.1.13

GitHub already tests the code for every change. This list is only what a computer can't check by itself:
talking to Jarvis, listening to it, clicking around, or using two PCs. You don't need to be a programmer.

Start with "Run self-check" at the top of the Tests window: Jarvis checks most things by itself in about
2 minutes, so these tests only cover what it can't.

How to do a test:
- Do the steps in order. Words in quotes are what you say out loud.
- Each step says what you should see or hear ("Expected"). If you do, the step passed.
- Steps marked "Extra" are in a drop-down. Do them if you have time.
- When you finish a test, tap Passed, Mixed or Failed in the Tests window. For Mixed or Failed, say which
  step went wrong and send it to the owner. Never send API keys or passwords.

In this app: open Settings and click the "?" at the bottom left to see this list.

## 1. Settings window tour
Added: 2026-12-03 (was tests 12, 14, 15, 17 and 22). Updated: 2026-12-04 (faster theme change, long text wraps; Jarvis's voice volume; pop-up stays put after a restart; pop-up size). Updated: 2026-12-06 (presets)
Time: about 15 minutes
No graphics card needed.
The self-check already opened every page in every theme and looked for text that's cut off. This test covers what it can't: how things look up close, and clicking.
1. Open each settings picture from "See pictures" and zoom in. Expected: every page is readable, nothing overlaps or is cut off, and edges are smooth (no jagged pixels).
2. Type "screenshot" in "Search settings". Expected: it jumps to Screen & audio and highlights the matching lines.
3. On Voice, rest the mouse on "Microphone" for a second. Expected: a small box explains it.
4. Click the "?" next to the sensitivity slider. Expected: a dark box explains it, and OK closes it.
5. Voice > "Jarvis's voice volume": drag the slider to about 30 % and let go. Expected: a short beep, quieter than before. Your PC volume (taskbar speaker icon) doesn't change.
6. Say "Hey Jarvis, speak up." Expected: the answer is louder, and the slider moves up (about 45 %) while the window is open.
7. Say "Hey Jarvis, your voice to 80 percent." Then say "Hey Jarvis, volume 30." Expected: the first changes only Jarvis's voice (slider at 80 %), the second only the PC volume. Then quit Jarvis from the tray and start it again. Expected: the slider is still at 80 %.
8. General: switch on "Minimize to the tray", click Save, then click the window's minimize button (_). Expected: the window disappears from the taskbar.
9. Right-click the tray icon > Open settings. Expected: the window comes back. Switch "Minimize to the tray" off again and Save.
10. Leave Settings open. Right-click the tray icon > Move on-screen panel, drag the pop-up somewhere new, and double-click it. Then click Save in Settings. Expected: the pop-up stays where you put it (it doesn't jump back).
11. Quit Jarvis from the tray and start it again. Say "Hey Jarvis, what time is it?" Expected: the pop-up shows in the same spot. Do this twice. (Just once after updating, if Windows display scale is above 100 %, it may start in a different spot: move it back, then do this step.)
12. Look > "Size of the on-screen panel": drag the slider slowly to 150 % and let go, then to 75 %. Expected: the pop-up shows while you drag and grows and shrinks evenly: text, orb and frame together, the lines of text stay the same, edges stay smooth (zoom in), and its corner nearest the screen edge stays where it was. Then quit Jarvis from the tray and start it again, and say "Hey Jarvis, what time is it?" Expected: the pop-up is still at that size, in the same spot. Put it back to 100 %.
13. Look > "Look of this settings window": pick Tactical and click Save. Expected: within about a second the whole window switches to the new look in one go (you don't watch it redraw bit by bit), and it stays on the Look page. Then click through a few other pages. Expected: each one shows straight away in the new look.
14. Click a "?" next to a setting. Expected: the box uses the Tactical colours too.
15. Put the theme back to "Jarvis (standard)" and Save. Expected: the normal look is back.
16. General > Presets: click Gaming. Expected: the Gaming box gets a blue edge and a list under it shows what will change (for example "How Jarvis replies: Both → Spoken"). Click Cancel, open Settings again. Expected: nothing changed.
17. Click Gaming again, then Save. Say "Hey Jarvis, what time is it?" Expected: Jarvis speaks the whole answer. Then click Default and Save, and ask a long question ("Hey Jarvis, explain how rainbows form"). Expected: Jarvis speaks a few sentences and shows the rest on screen.
18. Click "+ Save as preset", type Test and press Enter. Expected: a "Test" button appears next to "Your presets". Click the × next to it and then Yes. Expected: it disappears. On a PC with a graphics card, one box says "Suggested for this PC" (needs the PC hardware check, otherwise no box says it).
19. Extra: change the theme while on the Voice page and talking. Expected: after Save, the mic level bar still moves.
20. Extra: AI page: add OpenAI, type in the Gemini key box, click "Move up" on OpenAI. Expected: what you typed is still there. Click Cancel.
21. Extra: About > Check for updates, and if an update shows, click Update. Expected: a Yes / No box asks first. Click No.
22. Extra: switch Windows between Light and Dark mode and open Settings. Expected: readable in both.

## 2. Calendar, ClickUp and reminders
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

## 3. A new friend's first start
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

## 4. Two PCs: linking, intercom and jumpscares
Added: 2026-12-03 (was tests 1, 24 and 25). Linking steps updated 2026-12-04 (simpler linking).
Time: about 20 minutes
You need two Windows PCs with Jarvis on the same home network. PC A gets pranked; PC B sends. On PC B, have a picture and a short sound (MP3 or WAV) ready. No graphics card needed.
If Windows Firewall asks about Python, tick "Private networks" only and click Allow.
Run the self-check on both PCs at the end: "Linked PCs" should be green.
1. On both PCs: Settings > Linked PCs, switch on "Link this PC with other Jarvis PCs at home" (no Save needed). Expected: it says "On. Other PCs see it as ...", and within a few seconds each PC lists the other under "PCs at home".
2. On PC B, click Link next to PC A. Expected: PC B shows a 6-digit code, and a box pops up on PC A saying "(PC B) wants to link with this PC". On PC A, type the code. Expected: it links by itself after the 6th digit; PC A says "Linked with (PC B)", PC B says "Linked with (PC A)", and both list the other under "Linked PCs".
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
18. Extra: after step 8, click Remove on PC B too, then click Link next to PC A again. On PC A, type a wrong code. Expected: "That code didn't match" and the box stays open. Click "Not now", then click Link on PC B again straight away. Expected: PC B says PC A said Not now. Wait a minute and link them properly.
19. Extra: on PC A, open a game in borderless or windowed mode, then click Link on PC B. Expected: the box shows on top of the game, and typing the code works without leaving the game.
20. Extra: on PC A, click "Change name", type a new name and click "Save name". Expected: within a minute, PC B lists PC A by the new name (only while they're not linked yet; once linked, PC B keeps the name it saved).

## 5. Other AI services, local backup brain and Live voice mode
Added: 2026-12-03 (was tests 4 and 11). Updated: 2026-12-06 (local backup brain, writing out PC audio on this PC)
Time: about 10 minutes, plus about 20 minutes for the local brain's download (you can use your PC meanwhile)
Hardware for steps 8 to 12: best with a graphics card with 6 GB or more of video memory. Without one, the local brain runs on the processor, slowly. Step 13 works on any PC.
Steps 1 and 2 need an OpenAI or Anthropic key (Groq is already confirmed). The self-check already tests every key you've added.
A free Gemini key may have no Live quota. If Jarvis says that in step 3, that's fine: check that it still answers the normal way.
1. Settings > AI: add the service, paste the key, move it to the top, and Save. Say "Hey Jarvis, what's the capital of Japan?" Expected: a correct answer.
2. Say "Hey Jarvis, look at my screen, what do you see?" Expected: it describes the screen. Move Gemini back to the top.
3. Settings > Voice: switch on "Live voice mode" and Save. Say "Hey Jarvis, what's the weather like today?" Expected: a natural, faster answer.
4. Talk over it while it speaks. Expected: it stops and listens. Switch Live mode off afterwards.
5. Extra: in Live mode, ask a follow-up without "Hey Jarvis". Expected: it answers.
6. Extra: in Live mode, say "Set a timer for one minute." Expected: it goes off after a minute.
7. Extra: stay quiet for 20 seconds in Live mode. Expected: "Hey Jarvis" is needed again.
8. Settings > AI > "Local backup brain": read the grey line under the heading. Expected: it names your graphics card (or says it will use the processor) and gives a time per answer. Write that time down.
9. Click "Set up local brain". Expected: no windows pop up; the line next to the button shows the steps and a bar fills while it downloads (3-7 GB). At the end it says "Ready" and "Local brain (this PC)" is at the bottom of your list, switched on. The grey line now starts "Measured on this PC". You didn't have to click Save.
10. Switch off every service above the local brain and Save. Say "Hey Jarvis, what's the capital of Japan?" Expected: "Switching to Local brain (this PC) for a bit", then a correct answer in about the time the grey line says (the first one after a break takes a few seconds longer).
11. Say "Hey Jarvis, set a timer for one minute." Expected: the timer is set and goes off. Then say "Hey Jarvis, look at my screen, what do you see?" Expected: a rough description of the screen.
12. Start a game, play for a minute, then switch the services above back on and Save. Expected: the game runs as smoothly as before (the brain unloads a minute after its last answer). Extra: run the self-check. Expected: "Local backup brain: Working" with a time per answer.
13. Screen & audio: check "Write out speech on this PC" is on. Play a video where someone talks, and say "Hey Jarvis, listen for 10 seconds, what did they say?" Expected: a correct summary of what was said. Then play a song and say "Hey Jarvis, what song is this?" Expected: it still names the song (that one goes to Gemini).

## 6. Custom wake word (optional)
Added: 2026-11-17
Time: about an hour
You need a Google account for the free online notebook. No graphics card needed on your PC.
1. Settings > Voice: click "Train a custom wake word (advanced)..." and follow the steps. Expected: your word appears in the "Wake word" list.
2. Pick it and Save. Expected: your word wakes Jarvis and "Hey Jarvis" doesn't. Set it back to "Hey Jarvis" afterwards.

## 7. Wake word: fewer mistakes, no lost commands
Added: 2026-12-04
Time: about 15 minutes (step 5 while you play)
Needs a microphone. No graphics card needed. Best done on a PC where Jarvis has been waking up by mistake.
1. Settings > Voice: click "Test wake word" and say "Hey Jarvis" in your normal voice. Expected: "Wake word heard".
2. Say "Hey Jarvis", wait for the beep, count "one" in your head, then say "What time is it?". Expected: Jarvis tells you the time (before, it sometimes lost the question and said nothing).
3. Say "Hey Jarvis, what time is it?" in one breath, without waiting for the beep. Expected: Jarvis tells you the time.
4. Say "Hey Travis" and "Hey Charles" a few times. Expected: Jarvis doesn't wake up, or rarely.
5. Play a game or talk on Discord for about 30 minutes with the wake word on. Expected: Jarvis pops up by mistake less than before. If it still pops up, right after it happens use Send feedback (tray menu), tick "Include the last lines of the log" and say "woke up by mistake".
6. Extra: move the wake word sensitivity slider all the way left, Save, and repeat step 1. Expected: it still wakes when you say it clearly.
