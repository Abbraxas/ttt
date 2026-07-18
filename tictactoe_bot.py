#!/usr/bin/env python3
"""
Axiom Tic-Tac-Toe Bot - SIMPLE WORKING VERSION
"""

import os
import logging
from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery
from pyrogram.enums import ButtonStyle, ParseMode
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

try:
    API_ID = int(os.getenv("API_ID", 0))
    API_HASH = os.getenv("API_HASH", "")
    BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
except:
    exit(1)

app = Client("tictactoe_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

# Simple storage: chat_id -> game_data
games = {}

class Game:
    def __init__(self, chat_id: int, p1_id: int, p1_name: str):
        self.chat_id = chat_id
        self.board = [''] * 9
        self.p1 = {'id': p1_id, 'name': p1_name, 'symbol': 'X'}
        self.p2 = {'id': None, 'name': None, 'symbol': 'O'}
        self.turn = 'X'
        self.winner = None
        self.over = False
        self.moves = 0

def get_keyboard(game: Game) -> InlineKeyboardMarkup:
    kb = []
    for row in range(3):
        btns = []
        for col in range(3):
            pos = row * 3 + col
            cell = game.board[pos]
            text = "❌" if cell == 'X' else "⭕" if cell == 'O' else "·"
            btns.append(InlineKeyboardButton(text, callback_data=f"m{pos}", style=ButtonStyle.SUCCESS))
        kb.append(btns)
    
    if game.over:
        if game.winner:
            w = game.p1['name'] if game.winner == 'X' else game.p2['name']
            status = f"🏆 {w} Wins!"
        else:
            status = "🤝 Draw!"
    else:
        cur = game.p1 if game.turn == 'X' else game.p2
        if cur['name']:
            sym = "❌" if game.turn == 'X' else "⭕"
            status = f"⏳ {cur['name']}'s Turn {sym}"
        else:
            status = "⏳ Waiting for Player 2..."
    
    kb.append([InlineKeyboardButton(status, callback_data="st")])
    if not game.over and game.p2['id']:
        kb.append([InlineKeyboardButton("🔄 New Game", callback_data="ng")])
    
    return InlineKeyboardMarkup(kb)

def get_text(game: Game) -> str:
    p1 = f"<a href='tg://user?id={game.p1['id']}'>{game.p1['name']}</a>"
    p2 = f"<a href='tg://user?id={game.p2['id']}'>{game.p2['name']}</a>" if game.p2['name'] else "Waiting..."
    txt = f"❌ **P1:** {p1}\n **P2:** {p2}\n\n"
    
    if game.over:
        if game.winner:
            w = game.p1['name'] if game.winner == 'X' else game.p2['name']
            txt += f"🏆 **{w} WINS!**"
        else:
            txt += "🤝 **Draw!**"
    else:
        cur = game.p1 if game.turn == 'X' else game.p2
        if cur['name']:
            txt += f"⏳ **{cur['name']}'s Turn**\nTap to play!"
        else:
            txt += " **/join** to play!"
    return txt

@app.on_message(filters.command("start"))
async def start(c, m):
    await m.reply("⭕ **Tic-Tac-Toe**\n/new - Start game\n/join - Join game\n\nTap green button to play!")

@app.on_message(filters.command("new"))
async def newgame(c, m):
    cid = m.chat.id
    if cid in games:
        return await m.reply("⛔ Game already active!")
    
    game = Game(cid, m.from_user.id, m.from_user.first_name)
    games[cid] = game
    
    await m.reply(get_text(game), reply_markup=get_keyboard(game), parse_mode=ParseMode.MARKDOWN)

@app.on_message(filters.command("join"))
async def joingame(c, m):
    cid = m.chat.id
    if cid not in games:
        return await m.reply("❌ No game found! Use /new")
    
    game = games[cid]
    if game.p2['id']:
        return await m.reply("⛔ Game already full!")
    if m.from_user.id == game.p1['id']:
        return await m.reply("⛔ You created the game!")
    
    game.p2['id'] = m.from_user.id
    game.p2['name'] = m.from_user.first_name
    
    await m.reply(f"✅ {m.from_user.first_name} joined! {game.p1['name']} starts.")
    
    # Send new board message
    await m.reply(get_text(game), reply_markup=get_keyboard(game), parse_mode=ParseMode.MARKDOWN)

@app.on_callback_query(filters.regex(r"^m(\d+)$"))
async def move(c, q):
    cid = q.message.chat.id
    if cid not in games:
        return await q.answer("Game not found!", show_alert=True)
    
    game = games[cid]
    pos = int(q.data[1:])
    
    if game.over:
        return await q.answer("Game over!", show_alert=True)
    if not game.p2['id']:
        return await q.answer("Wait for player 2!", show_alert=True)
    
    cur = game.p1 if game.turn == 'X' else game.p2
    if q.from_user.id != cur['id']:
        return await q.answer(f"⏳ {cur['name']}'s turn!", show_alert=True)
    if game.board[pos]:
        return await q.answer("❌ Already filled!", show_alert=True)
    
    # Make move
    game.board[pos] = game.turn
    game.moves += 1
    
    # Check win
    wins = [[0,1,2],[3,4,5],[6,7,8],[0,3,6],[1,4,7],[2,5,8],[0,4,8],[2,4,6]]
    if any(all(game.board[p]==game.turn for p in w) for w in wins):
        game.winner = game.turn
        game.over = True
    elif game.moves == 9:
        game.over = True
    else:
        game.turn = 'O' if game.turn == 'X' else 'X'
    
    # Send updated board
    await q.message.reply(get_text(game), reply_markup=get_keyboard(game), parse_mode=ParseMode.MARKDOWN)
    await q.answer("✅ Move made!")

@app.on_callback_query(filters.regex("^(st|ng)$"))
async def other(c, q):
    if q.data == "ng":
        cid = q.message.chat.id
        if cid in games:
            game = games[cid]
            # Swap players
            game.p1, game.p2 = game.p2, game.p1
            game.board = [''] * 9
            game.turn = 'X'
            game.winner = None
            game.over = False
            game.moves = 0
            
            await q.message.edit_text(get_text(game), reply_markup=get_keyboard(game), parse_mode=ParseMode.MARKDOWN)
            await q.answer("🔄 New Game!")
    else:
        await q.answer()

if __name__ == "__main__":
    logger.info(" Tic-Tac-Toe Bot Started")
    app.run()
