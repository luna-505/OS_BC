# OptiBot Mini-Clone
Scrapes support.optisigns.com, converts articles to Markdown, and uploads
new or changed ones to a Gemini File Search store.

## Setup
Requires Docker, Python 3.15 and a Gemini API key.

    git clone https://github.com/luna-505/OS_BotClone
    cd OS_BotClone
    cp .env.sample .env 
Then set API_KEY in .env

## How to run locally
Scrape and upload: 

    docker build -t main.py .
    docker run -e API_KEY=your_key main.py

The first run uploads every article, so it takes a while.
Later runs upload only new or changed ones.

Then ask OptiBot, using the same API key:

    pip install -r requirements.txt
    python3 gemini_optibot.py

**Chunking:** 500 tokens per chunk with 100 overlap, so context that
crosses a chunk boundary isn't lost.

## Daily job logs

The scraper-uploader runs once a day on GitHub Actions:
[View run logs](<https://github.com/luna-505/OS_BotClone/actions/workflows/daily.yml>)

## Screenshot

![OptiBot answering "How do I add a YouTube video?"](screenshot.jpg)