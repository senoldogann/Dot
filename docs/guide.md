# A guide to Dot

Dot is an assistant that runs on your Mac and takes requests in plain English. It can use your apps, files and browser
to do the work, and it keeps a record you can check later.

## Install Dot

On a Mac running macOS 15.2 or later, download the Mac installer from the
[latest release](https://github.com/senoldogann/Dot/releases/latest). Open the download, drag Dot into Applications,
then open Dot and choose **Set up Dot**. Follow the prompts to choose the AI service Dot will use.

## Add Dot to your iPhone

On your Mac, open **Settings › Phone** and follow the steps to set up Tailscale, which connects your devices privately.
Install Tailscale on your iPhone and sign in to the same account. Open the Dot address shown on your Mac in Safari.
From Safari's Share menu, choose **Add to Home Screen**, then open Dot from its new icon and enter the sign-in code
from the Mac. Leave the Mac on and connected when you want to use Dot away from home.

If you already have the experimental **Dot Next** app, use the pairing QR code instead. Installing Dot Next itself
requires Xcode and iOS 26 or later. [See the native app installation steps](https://github.com/senoldogann/Dot/tree/main/ios#install-from-xcode)
or [get help pairing your phone](phone.md).

## Start a conversation

Open Dot on your Mac and type a request, such as “Make a packing list for a weekend away.” Once Dot answers, ask a
follow-up like “Make it fit in a carry-on.” You can open **Show steps** on the answer to see what Dot did.

## Try a real task

Connect mail and calendar accounts under [Settings › Connectors](extending.md#settings--connectors) before using them.

- **Mail:** “Find the hotel confirmation in my inbox and tell me the check-in time.”
- **Calendar:** “Look at tomorrow's calendar and find a free hour in the afternoon.”
- **Browser:** “Open the library website and check its Saturday hours.” Install Chrome to use the browser tools.
- **Phone:** While you're away, open Dot on your iPhone and ask, “Find the packing list we made on my Mac.”
- **Schedules:** “Every Friday at 4 p.m., summarize next week's calendar.” Review or turn it off in **Settings › Scheduled tasks**.

## Know when Dot asks

Payments always need your approval, even in **Yolo** or **Free mode**. In **Ask** or **Supervised** mode, Dot waits
for your yes before a step it recognizes as sending a message or posting publicly in your name. In **Auto**, a review model
can answer that check for tasks you start; when Dot starts a task on its own initiative, it still asks you first.
**Yolo** and **Free mode** can send or post without asking, so leave them off if you want to review what goes out.
[Read the safety rules](safety.md#safety).

## Stop work or check what happened

- To stop work in one chat, use **Stop** in that chat.
- To stop all running tasks and pause scheduled work, use **Settings › System › Emergency stop** on the Mac.
  The banner lets you release it when you're ready.
- To see what happened, reopen the chat. The answer gives the result, and **Show steps** lists the actions Dot took.
  Stopping a task does not undo actions that already happened.
