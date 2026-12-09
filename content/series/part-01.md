# Ship Your First AI-Built App, Part 1: Define the app before you prompt the coding agent

Imagine opening a shared spreadsheet to find out who borrowed the last wireless microphone. Two rows say “checked out,” one says “returned,” and none tells you whether the mic is in the equipment cabinet right now.

“Build an equipment management app” leaves the coding agent to decide whose job to solve and which features to build. A clearer first version has one job: help the equipment desk worker tell whether the mic is available and record who has it.

## Summary

Write a one-page build brief and three checks that show whether your first version does its job.

## Turn a problem into a one-page build brief

Describe the user, the moment they need help, and what they should be able to see or do. Then set a boundary for the first version. Decisions about permissions, reminders, and reports can wait when the first demonstration uses sample data on one computer.

Here’s an illustrative brief for a media lab checkout app:

- **User and situation.** A student worker needs to check a microphone’s status while someone is waiting to borrow it.
- **First version.** List the equipment. The worker can check out an item, see who has it, and mark it returned. Use sample names and keep records in the same browser on the same desk computer.
- **Save for later.** Sign-in, reminders, barcode scanning, and syncing across devices.
- **Decide before building.** Is a borrower name required? For this version, yes. Who can edit the records? For this exercise, one worker uses the demo on one device. A real multi-user deployment needs its own access and data decisions.

## Write three checks you can run by hand

An acceptance check states what you should see if a feature works. Write the starting situation, the action, and the expected result. Martin Fowler describes this as the Given–When–Then format.

1. **Check out and reload.** Start with Mic 03 marked Available. Check it out to the sample borrower Jordan Lee, then reload. Mic 03 still shows Checked out and Jordan Lee.
2. **Reject an incomplete checkout.** Start with Mic 04 marked Available. Try to check it out with the borrower field empty. The screen asks for a name, and Mic 04 stays Available.
3. **Return an item.** Start with Mic 03 checked out. Mark it returned. Mic 03 shows Available, and the borrower name clears.

## Try it

1. Pick a task you or someone you know has already done this week. Write down what happened the last time, including the moment you had to stop, look something up, or ask for help.
2. Draft a first version that addresses that moment. Name one user and one action that makes their task easier.
3. Write three checks covering a successful action, a common mistake, and what should happen when you revisit the app.

Before you open the coding agent, ask yourself: **Which feature would I remove if I had to demonstrate the core task tomorrow?** Put that feature on your “save for later” list. Then read your three checks without the brief. If they leave you guessing what the user needs, rewrite the expected results.

Keep your brief. In Part 2, you’ll turn it into a coding-agent prompt and ask for a plan you can review before any files change.

## Sources

- Testing format: [Martin Fowler’s Given–When–Then guide](https://martinfowler.com/bliki/GivenWhenThen.html).
- The reflection exercise draws on Dan Koe’s practice of turning a question into a concrete next move. [Dan Koe’s “How to fix your entire life in 1 day”](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1).
