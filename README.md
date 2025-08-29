# Wildberries Reviews Telegram Bot

This repository contains a simple Telegram bot that monitors product reviews on Wildberries and allows you to reply to them from your Telegram chat.  
It is designed as a starting point—you can extend it with automatic reply templates, keyword‑based upsell recommendations, or any other business logic.

## Features

* Fetches recent feedbacks from the Wildberries API using your API token.
* Sends new reviews to a specified Telegram chat for manual approval.
* Supports sending replies to reviews via a bot command.
* Optional automatic recommendations: you can configure a mapping of product article numbers (NM codes) to related accessories.  
  When a review arrives for a product in the map, the bot will include these recommendations in its default reply.

## Getting Started

### Prerequisites

You will need:

* Python 3.8 or higher.
* A Telegram bot token from [@BotFather](https://t.me/BotFather).
* A Wildberries API token with access to the **Questions and Feedbacks** scope (without "read only").

Install Python dependencies:

```sh
pip install -r requirements.txt
```

### Environment variables

Create a `.env` file in the root of the repository with the following keys:

```
TELEGRAM_TOKEN=<your Telegram bot token>
WB_TOKEN=<your Wildberries API token>
ADMIN_CHAT_ID=<your Telegram chat ID>
```

You can find your `ADMIN_CHAT_ID` by messaging [@userinfobot](https://t.me/userinfobot) in Telegram.  
The bot will send logs and incoming feedback notifications to this chat.

### Running the bot

To start the bot run:

```sh
python wb_reviews_bot.py
```

The bot will immediately poll for new reviews and notify you about them.  
You can reply to a review using the `/reply` command in Telegram:

```
/reply <feedback_id> <your message>
```

Replace `<feedback_id>` with the numerical identifier of the review (it will be included in the notification message).

### Configuring up‑sell recommendations

Review related products and accessories in `related_products.json`.  
The keys are main product articles (NM codes) and the values are lists of accessory articles to recommend.  
Example:

```
{
  "297435086": ["WW145815", "310031679"],
  "309686820": ["WW145815", "310031679"]
}
```

When a review arrives for any of the listed articles, the bot appends a suggestion to the default reply.

### Disclaimer

This is a community script provided without warranty.  
Always test thoroughly before using in production.  
The Wildberries API may change, so keep an eye on updates and adjust the code as necessary.