# Getting started

Install Dot on a Mac running macOS 15.2 or later. Dot runs on the Mac and you can chat with it from your browser or
phone.

## Install the Mac app

Download the universal DMG from the [latest release](https://github.com/senoldogann/Dot/releases/latest), drag Dot
into Applications and open it. **Set up Dot** installs the background service and asks you to choose a model.
[Installation details](overview.md#with-the-app-no-terminal)

### From source

Install [uv](https://docs.astral.sh/uv/), Python 3.13, ripgrep and Xcode's Command Line Tools. You can install uv and
ripgrep with `brew install uv ripgrep`, Python with `uv python install 3.13` and the Command Line Tools with
`xcode-select --install`. Install [Google Chrome](https://www.google.com/chrome/) if you want Dot to use its browser tools.

```sh
git clone https://github.com/senoldogann/Dot.git
cd Dot
uv run dotx setup
```

The last command installs the project dependencies, lets you choose a model and sets up the service. Run
`uv run dotx open` to open the web UI signed in. [Checkout setup details](overview.md#from-a-checkout-for-development)

## Connect a model

Choose a provider during setup or open **Settings › AI services** to connect one, and the model picker of the message box to choose
the model of a task. For Ollama, start its local server and install a model that supports tools. Ollama cloud
models also require `ollama signin`. Hosted models receive the conversation and the tool results a task uses.
[Models and providers](models.md) · [What leaves this Mac](safety.md#what-leaves-this-mac)

## Start your first chat

On the home screen, choose your model and type a goal, such as “Make a checklist for packing for a weekend trip.”
Open **Show steps** to see what Dot did. Read the [safety contract](safety.md#safety) before asking Dot to work with
files or accounts you care about.

## Connect your phone

Open **Settings › Devices** on the Mac and follow the steps to set up Tailscale. On your iPhone, sign in to the same
tailnet, then use the pairing QR code with Dot Next if you already have the app. You can also open Dot in Safari,
add it to your Home Screen and sign in with the code shown on the Mac. [Phone setup and pairing](phone.md)
