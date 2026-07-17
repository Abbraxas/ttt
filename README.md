# 🎮 Sudoku Telegram Bot

A production-ready Sudoku game bot for Telegram with AI-generated puzzles!

## ✨ Features

- 🤖 **AI-Generated Puzzles** - Never the same puzzle twice!
-  **4 Difficulty Levels** - Easy, Medium, Hard, Expert
- 🎮 **Inline Button Interface** - Easy to play
-  **Hint System** - Get help when stuck
- 📊 **Statistics Tracking** - Track your progress
- 🏆 **Score System** - Compete for high scores
- ☁️ **Deploy Anywhere** - VPS, Heroku, Railway

## 🚀 Quick Start

### 1. Clone Repository
```bash
git clone https://github.com/AxlommCoder7/axiomsudoku.git
cd sudoku

pip install -r requirements.txt

cp .env.example .env
nano .env

TELEGRAM_BOT_TOKEN=your_bot_token
OPENAI_API_KEY=your_openai_key

python sudoku_bot.py
