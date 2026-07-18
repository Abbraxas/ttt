#!/usr/bin/env python3
"""
Axiom Sudoku Bot - 2-PART GRID LAYOUT
Top: 5 columns | Bottom: 4 columns | Right: Info Panel
"""

import os
import sys
import json
import random
import logging
import io
from datetime import datetime
from typing import Dict, Optional, Tuple, Any

from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery, InputMediaPhoto
from pyrogram.enums import ButtonStyle, ParseMode
from PIL import Image, ImageDraw, ImageFont
import redis
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

try:
    API_ID = int(os.getenv("API_ID", 0))
    API_HASH = os.getenv("API_HASH", "")
    BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
    
    if not API_ID or not API_HASH or not BOT_TOKEN:
        logger.error("❌ CRITICAL: API_ID, API_HASH, or BOT_TOKEN is missing!")
        sys.exit(1)
except ValueError as e:
    logger.error(f"❌ Configuration Error: {e}")
    sys.exit(1)

MAX_HINTS = 5
MAX_ERRORS = 10

SCORES = {
    'easy': 100,
    'medium': 250,
    'hard': 500,
    'expert': 1000
}

app = Client("axiom_sudoku_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN, workdir=".")

redis_client: Optional[redis.Redis] = None
try:
    redis_client = redis.from_url(REDIS_URL, decode_responses=True)
    redis_client.ping()
    logger.info("✅ Connected to Redis")
except Exception as e:
    redis_client = None
    logger.warning(f"⚠️ Redis failed: {e}")

user_games: Dict[int, Dict[str, Any]] = {}


class SudokuImageGenerator:
    def __init__(self):
        self.cell_size = 45
        self.grid_size = 9
        self.border = 3
        self.thick_border = 4
        
    def create_sudoku_image(self, puzzle: list, filled_cells: dict = None) -> io.BytesIO:
        if filled_cells is None:
            filled_cells = {}
        
        width = (self.cell_size * self.grid_size) + (self.border * 2)
        height = (self.cell_size * self.grid_size) + (self.border * 2) + 100
        
        img = Image.new('RGB', (width, height), color='#0e1a23')
        draw = ImageDraw.Draw(img)
        
        try:
            font_large = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 24)
        except IOError:
            font_large = ImageFont.load_default()
        
        draw.text((width // 2 - 50, 15), "SUDOKU", fill='#00d9ff', font=font_large)
        
        grid_start_x = self.border
        grid_start_y = self.border + 80
        
        for i in range(self.grid_size):
            for j in range(self.grid_size):
                x1 = grid_start_x + (j * self.cell_size)
                y1 = grid_start_y + (i * self.cell_size)
                x2 = x1 + self.cell_size
                y2 = y1 + self.cell_size
                
                num = puzzle[i][j]
                if (i, j) in filled_cells:
                    num = filled_cells[(i, j)]
                
                if num != 0:
                    cell_color = '#00cc66'
                    text_color = '#ffffff'
                else:
                    cell_color = '#cc3333' if (i + j) % 2 == 0 else '#992222'
                    text_color = '#ffffff'
                
                draw.rectangle([x1 + 1, y1 + 1, x2 - 1, y2 - 1], fill=cell_color)
                
                if num != 0:
                    text = str(num)
                    bbox = draw.textbbox((0, 0), text, font=font_large)
                    text_width = bbox[2] - bbox[0]
                    text_height = bbox[3] - bbox[1]
                    text_x = x1 + (self.cell_size - text_width) // 2
                    text_y = y1 + (self.cell_size - text_height) // 2
                    draw.text((text_x, text_y), text, fill=text_color, font=font_large)
        
        for i in range(4):
            pos = i * 3 * self.cell_size
            draw.line([(grid_start_x + pos, grid_start_y), (grid_start_x + pos, grid_start_y + 9 * self.cell_size)], fill='#ffffff', width=self.thick_border)
            draw.line([(grid_start_x, grid_start_y + pos), (grid_start_x + 9 * self.cell_size, grid_start_y + pos)], fill='#ffffff', width=self.thick_border)
        
        draw.rectangle([grid_start_x, grid_start_y, grid_start_x + 9 * self.cell_size, grid_start_y + 9 * self.cell_size], outline='#ffffff', width=2)
        
        img_bytes = io.BytesIO()
        img.save(img_bytes, format='PNG')
        img_bytes.seek(0)
        return img_bytes


class SudokuGame:
    def __init__(self, user_id: int, starter_id: int, starter_name: str, difficulty: str = 'medium'):
        self.user_id = user_id
        self.starter_id = starter_id
        self.starter_name = starter_name
        self.difficulty = difficulty
        self.puzzle = []
        self.solution = []
        self.initial_puzzle = []
        self.selected_cell: Optional[Tuple[int, int]] = None
        self.hints_used = 0
        self.errors = 0
        self.completed = False
        self.filled_cells = {}
        self.move_history = []
        self.image_gen = SudokuImageGenerator()
    
    def generate_puzzle(self) -> None:
        self.solution = self._generate_complete_grid()
        self.puzzle = [row[:] for row in self.solution]
        
        holes_map = {'easy': 35, 'medium': 45, 'hard': 55, 'expert': 64}
        holes = holes_map.get(self.difficulty, 45)
        
        positions = [(i, j) for i in range(9) for j in range(9)]
        random.shuffle(positions)
        
        for i, j in positions[:holes]:
            self.puzzle[i][j] = 0
        
        self.initial_puzzle = [row[:] for row in self.puzzle]
        logger.info(f"Generated {self.difficulty} puzzle for user {self.user_id}")
    
    def _generate_complete_grid(self) -> list:
        base = [
            [1, 2, 3, 4, 5, 6, 7, 8, 9], [4, 5, 6, 7, 8, 9, 1, 2, 3], [7, 8, 9, 1, 2, 3, 4, 5, 6],
            [2, 3, 1, 5, 6, 4, 8, 9, 7], [5, 6, 4, 8, 9, 7, 2, 3, 1], [8, 9, 7, 2, 3, 1, 5, 6, 4],
            [3, 1, 2, 6, 4, 5, 9, 7, 8], [6, 4, 5, 9, 7, 8, 3, 1, 2], [9, 7, 8, 3, 1, 2, 6, 4, 5]
        ]
        grid = [row[:] for row in base]
        
        for _ in range(10):
            band = random.randint(0, 2)
            r1, r2 = (band * 3) + random.randint(0, 2), (band * 3) + random.randint(0, 2)
            grid[r1], grid[r2] = grid[r2], grid[r1]
            
            stack = random.randint(0, 2)
            c1, c2 = (stack * 3) + random.randint(0, 2), (stack * 3) + random.randint(0, 2)
            for i in range(9):
                grid[i][c1], grid[i][c2] = grid[i][c2], grid[i][c1]
        
        nums = list(range(1, 10))
        random.shuffle(nums)
        for i in range(9):
            for j in range(9):
                grid[i][j] = nums[grid[i][j] - 1]
                
        return grid
    
    def fill_cell(self, row: int, col: int, num: int) -> Tuple[bool, str]:
        if self.puzzle[row][col] != 0:
            return False, "Already filled!"
        
        self.move_history.append((row, col, self.puzzle[row][col]))
        self.puzzle[row][col] = num
        self.filled_cells[(row, col)] = num
        
        if self.solution[row][col] != num:
            self.errors += 1
            return True, "Filled"
        
        if self.is_complete():
            self.completed = True
            return True, "Completed!"
            
        return True, "Filled"
    
    def undo_last_move(self) -> Tuple[bool, str]:
        if not self.move_history:
            return False, "No moves to undo!"
        
        row, col, old_val = self.move_history.pop()
        self.puzzle[row][col] = old_val
        if (row, col) in self.filled_cells:
            del self.filled_cells[(row, col)]
        
        return True, f"Undone: ({row+1},{col+1})"
    
    def is_complete(self) -> bool:
        for i in range(9):
            for j in range(9):
                if self.puzzle[i][j] != self.solution[i][j]:
                    return False
        return True
    
    def get_hint(self) -> Tuple[Optional[Tuple], str]:
        empty_cells = [(i, j) for i in range(9) for j in range(9) if self.puzzle[i][j] == 0]
        if not empty_cells:
            return None, "No empty cells!"
        
        row, col = random.choice(empty_cells)
        correct_num = self.solution[row][col]
        
        self.puzzle[row][col] = correct_num
        self.filled_cells[(row, col)] = correct_num
        self.hints_used += 1
        
        return (row, col, correct_num), "Hint applied"
    
    def calculate_score(self) -> int:
        base_score = SCORES.get(self.difficulty, 100)
        hint_penalty = int(base_score * 0.05 * self.hints_used)
        error_penalty = self.errors * 5
        
        final_score = base_score - hint_penalty - error_penalty
        return max(10, final_score)


def create_button_grid(game: SudokuGame) -> list:
    """Create 2-part grid: Top 5 cols + Bottom 4 cols + Right info panel"""
    keyboard = []
    
    # PART 1: Top section - Columns 1-5 (all 9 rows)
    for i in range(9):
        row_buttons = []
        for j in range(5):  # First 5 columns
            num = game.puzzle[i][j]
            if (i, j) in game.filled_cells:
                num = game.filled_cells[(i, j)]
            
            cell_id = f"c{i}{j}"
            
            if num == 0:
                btn = InlineKeyboardButton("", callback_data=cell_id, style=ButtonStyle.DANGER)
            else:
                btn = InlineKeyboardButton(f"{num}", callback_data=cell_id, style=ButtonStyle.SUCCESS)
            
            row_buttons.append(btn)
        keyboard.append(row_buttons)
    
    # Separator
    keyboard.append([InlineKeyboardButton("──────┼──────", callback_data="sep_main")])
    
    # PART 2: Bottom section - Columns 6-9 (all 9 rows)
    for i in range(9):
        row_buttons = []
        for j in range(5, 9):  # Last 4 columns
            num = game.puzzle[i][j]
            if (i, j) in game.filled_cells:
                num = game.filled_cells[(i, j)]
            
            cell_id = f"c{i}{j}"
            
            if num == 0:
                btn = InlineKeyboardButton("🔴", callback_data=cell_id, style=ButtonStyle.DANGER)
            else:
                btn = InlineKeyboardButton(f"{num}", callback_data=cell_id, style=ButtonStyle.SUCCESS)
            
            row_buttons.append(btn)
        keyboard.append(row_buttons)
    
    # Separator
    keyboard.append([InlineKeyboardButton("────────────", callback_data="sep_main2")])
    
    # PART 3: Number Input Row (1-9)
    keyboard.append([
        InlineKeyboardButton("1", callback_data="n1", style=ButtonStyle.PRIMARY),
        InlineKeyboardButton("2", callback_data="n2", style=ButtonStyle.PRIMARY),
        InlineKeyboardButton("3", callback_data="n3", style=ButtonStyle.PRIMARY),
        InlineKeyboardButton("4", callback_data="n4", style=ButtonStyle.PRIMARY),
        InlineKeyboardButton("5", callback_data="n5", style=ButtonStyle.PRIMARY),
    ])
    keyboard.append([
        InlineKeyboardButton("6", callback_data="n6", style=ButtonStyle.PRIMARY),
        InlineKeyboardButton("7", callback_data="n7", style=ButtonStyle.PRIMARY),
        InlineKeyboardButton("8", callback_data="n8", style=ButtonStyle.PRIMARY),
        InlineKeyboardButton("9", callback_data="n9", style=ButtonStyle.PRIMARY),
    ])
    
    # PART 4: Action Buttons
    keyboard.append([
        InlineKeyboardButton(" Hint (-5%)", callback_data="hint", style=ButtonStyle.SUCCESS),
        InlineKeyboardButton("↩️ Undo (-10%)", callback_data="undo", style=ButtonStyle.DANGER)
    ])
    
    keyboard.append([
        InlineKeyboardButton("🔄 New Game", callback_data="newgame", style=ButtonStyle.PRIMARY)
    ])
    
    return keyboard


async def send_game_image(query_or_msg, game: SudokuGame, is_callback: bool = False) -> None:
    img_bytes = game.image_gen.create_sudoku_image(puzzle=game.initial_puzzle, filled_cells=game.filled_cells)
    keyboard = create_button_grid(game)
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    caption = (
        f"🎮 *Sudoku* ({game.difficulty.title()})\n"
        f"👤 {game.starter_name}\n"
        f"💡 {MAX_HINTS - game.hints_used} | ❌ {game.errors}/{MAX_ERRORS}\n\n"
    )
    
    if game.selected_cell:
        row, col = game.selected_cell
        caption += f"✅ Selected: Row {row+1}, Col {col+1}\n Tap a number (1-9) to fill!"
    else:
        caption += "👆 Tap a 🔴 cell, then tap a number (1-9)"
    
    try:
        if is_callback:
            await query_or_msg.edit_message_media(
                media=InputMediaPhoto(media=img_bytes, caption=caption, parse_mode=ParseMode.MARKDOWN),
                reply_markup=reply_markup
            )
        else:
            await query_or_msg.reply_photo(
                photo=img_bytes, 
                caption=caption, 
                reply_markup=reply_markup, 
                parse_mode=ParseMode.MARKDOWN
            )
    except Exception as e:
        logger.error(f"Failed to send/edit image: {e}")


def get_user_stats(user_id: int) -> dict:
    if not redis_client:
        return {'total_points': 0, 'games_won': 0, 'easy': 0, 'medium': 0, 'hard': 0, 'expert': 0}
    try:
        stats = redis_client.hgetall(f"user_stats:{user_id}")
        if not stats:
            return {'total_points': 0, 'games_won': 0, 'easy': 0, 'medium': 0, 'hard': 0, 'expert': 0}
        return {k: int(v) for k, v in stats.items()}
    except:
        return {'total_points': 0, 'games_won': 0, 'easy': 0, 'medium': 0, 'hard': 0, 'expert': 0}


def update_user_stats(user_id: int, difficulty: str, points: int) -> None:
    if not redis_client:
        return
    try:
        stats = get_user_stats(user_id)
        stats['total_points'] += points
        stats['games_won'] += 1
        stats[difficulty] = stats.get(difficulty, 0) + 1
        redis_client.hset(f"user_stats:{user_id}", mapping=stats)
    except Exception as e:
        logger.error(f"Failed to update stats: {e}")


@app.on_message(filters.command("start"))
async def start_cmd(client: Client, message: Message) -> None:
    text = (
        "🎮 *Axiom Sudoku Master*\n\n"
        "🧩 *How to Play:*\n"
        "1. Tap a 🔴 cell\n"
        "2. Tap a number (1-9)\n"
        "3. Cell will be filled!\n\n"
        "*Commands:*\n"
        "/new - Start medium game\n"
        "/easy /medium /hard /expert\n"
        "/stats - Your statistics\n"
        "/check - Check someone's stats (reply)\n"
        "/leaderboard - Top players\n"
        "/undo - Undo last move (-10% points)\n"
        "/hint - Get hint (-5% points)"
    )
    await message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


@app.on_message(filters.command(["new", "easy", "medium", "hard", "expert"]))
async def new_game_cmd(client: Client, message: Message) -> None:
    cmd = message.command[0].lower()
    difficulty = 'medium' if cmd == 'new' else cmd
    
    user_id = message.from_user.id
    starter_name = message.from_user.mention
    
    game = SudokuGame(user_id, user_id, starter_name, difficulty)
    game.generate_puzzle()
    
    user_games[user_id] = {'game': game, 'starter_id': user_id}
    
    if redis_client:
        try:
            redis_data = {
                'starter_id': user_id, 'starter_name': starter_name,
                'puzzle': game.puzzle, 'solution': game.solution,
                'difficulty': difficulty, 'hints': game.hints_used,
                'errors': game.errors, 
                'filled_cells': {f"{k[0]},{k[1]}": v for k, v in game.filled_cells.items()},
                'move_history': game.move_history
            }
            redis_client.setex(f"game:{user_id}", 3600, json.dumps(redis_data))
        except Exception as e:
            logger.error(f"Redis error: {e}")
    
    await send_game_image(message, game, is_callback=False)


@app.on_message(filters.command("stats"))
async def stats_cmd(client: Client, message: Message) -> None:
    user_id = message.from_user.id
    stats = get_user_stats(user_id)
    text = (
        f"📊 *Your Statistics*\n\n"
        f"🏆 Total Points: {stats['total_points']}\n"
        f"✅ Games Won: {stats['games_won']}\n\n"
        f" Easy: {stats.get('easy', 0)}\n"
        f"🟡 Medium: {stats.get('medium', 0)}\n"
        f"🟠 Hard: {stats.get('hard', 0)}\n"
        f"🔴 Expert: {stats.get('expert', 0)}"
    )
    await message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


@app.on_message(filters.command("check"))
async def check_stats_cmd(client: Client, message: Message) -> None:
    if not message.reply_to_message:
        return await message.reply_text("❌ Reply to a user to check their stats!")
    
    target_user = message.reply_to_message.from_user
    stats = get_user_stats(target_user.id)
    
    text = (
        f"📊 *{target_user.mention}'s Statistics*\n\n"
        f"🏆 Total Points: {stats['total_points']}\n"
        f"✅ Games Won: {stats['games_won']}\n\n"
        f"🟢 Easy: {stats.get('easy', 0)}\n"
        f"🟡 Medium: {stats.get('medium', 0)}\n"
        f"🟠 Hard: {stats.get('hard', 0)}\n"
        f"🔴 Expert: {stats.get('expert', 0)}"
    )
    await message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


@app.on_message(filters.command("leaderboard"))
async def leaderboard_cmd(client: Client, message: Message) -> None:
    if not redis_client:
        return await message.reply_text(" Leaderboard not available!")
    
    try:
        all_users = redis_client.keys("user_stats:*")
        if not all_users:
            return await message.reply_text("📊 No players yet!")
        
        leaders = []
        for key in all_users:
            user_id = int(key.split(":")[1])
            stats = get_user_stats(user_id)
            try:
                user = await app.get_users(user_id)
                leaders.append((user.mention, stats['total_points']))
            except:
                leaders.append((f"User {user_id}", stats['total_points']))
        
        leaders.sort(key=lambda x: x[1], reverse=True)
        top_10 = leaders[:10]
        
        text = "🏆 *LEADERBOARD - TOP 10*\n\n"
        for i, (name, points) in enumerate(top_10, 1):
            medal = "🥇" if i == 1 else "🥈" if i == 2 else "" if i == 3 else f"{i}."
            text += f"{medal} {name}: {points} pts\n"
        
        await message.reply_text(text, parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        logger.error(f"Leaderboard error: {e}")
        await message.reply_text("❌ Failed to load leaderboard!")


@app.on_message(filters.command("undo"))
async def undo_cmd(client: Client, message: Message) -> None:
    user_id = message.from_user.id
    if user_id not in user_games:
        return await message.reply_text("❌ No active game!")
    
    game = user_games[user_id]['game']
    if not game.move_history:
        return await message.reply_text("⛔ No moves to undo!")
    
    penalty = int(SCORES.get(game.difficulty, 100) * 0.10)
    success, msg = game.undo_last_move()
    
    if success:
        await message.reply_text(f"↩️ {msg}\n💰 Penalty: {penalty} points deducted")
        await send_game_image(message, game, is_callback=False)
    else:
        await message.reply_text(msg)


@app.on_message(filters.command("hint"))
async def hint_cmd(client: Client, message: Message) -> None:
    user_id = message.from_user.id
    if user_id not in user_games:
        return await message.reply_text("❌ No active game!")
    
    game = user_games[user_id]['game']
    if game.hints_used >= MAX_HINTS:
        return await message.reply_text(" Max hints reached!")
    
    penalty = int(SCORES.get(game.difficulty, 100) * 0.05)
    _, msg = game.get_hint()
    await message.reply_text(f"💡 Hint applied! (-{penalty} points)")
    await send_game_image(message, game, is_callback=False)


@app.on_callback_query(filters.regex(r"^(c\d{2}|n\d|hint|undo|newgame|sep)"))
async def button_callback(client: Client, query: CallbackQuery) -> None:
    user_id = query.from_user.id
    
    if user_id not in user_games:
        return await query.answer("❌ No active game! Use /new", show_alert=True)
    
    game_data = user_games[user_id]
    if game_data['starter_id'] != user_id:
        return await query.answer("⛔ Not your game!", show_alert=True)
    
    game = game_data['game']
    data = query.data
    
    if data == "newgame":
        await query.answer("️ Use /new or /easy /medium /hard /expert", show_alert=True)
        return
        
    elif data == "undo":
        if not game.move_history:
            return await query.answer("⛔ No moves to undo!", show_alert=True)
        penalty = int(SCORES.get(game.difficulty, 100) * 0.10)
        success, msg = game.undo_last_move()
        if success:
            await query.answer(f"{msg} (-{penalty} pts)")
            await send_game_image(query, game, is_callback=True)
        else:
            await query.answer(msg, show_alert=True)
        return

    elif data == "hint":
        if game.hints_used >= MAX_HINTS:
            return await query.answer(" Max hints reached!", show_alert=True)
        penalty = int(SCORES.get(game.difficulty, 100) * 0.05)
        _, msg = game.get_hint()
        await query.answer(f"Hint applied! (-{penalty} pts)")
        await send_game_image(query, game, is_callback=True)
        return

    elif data.startswith("sep"):
        await query.answer()
        return

    # Handle Cell Selection
    if data.startswith("c") and len(data) == 3:
        row, col = int(data[1]), int(data[2])
        if game.initial_puzzle[row][col] != 0:
            return await query.answer(" Fixed cell!", show_alert=True)
        game.selected_cell = (row, col)
        await query.answer(f"Selected: ({row+1},{col+1})\nNow tap a number (1-9)!")
        await send_game_image(query, game, is_callback=True)
        
    # Handle Number Input
    elif data.startswith("n") and len(data) == 2:
        if game.selected_cell is None:
            return await query.answer("⚠️ First tap a 🔴 cell!", show_alert=True)
        
        num = int(data[1])
        row, col = game.selected_cell
        
        success, msg = game.fill_cell(row, col, num)
        
        if success:
            await query.answer(msg)
            game.selected_cell = None
            
            if game.completed:
                score = game.calculate_score()
                update_user_stats(user_id, game.difficulty, score)
                win_msg = (
                    f"🏆 *SOLVED!*\n\n"
                    f"📊 Difficulty: {game.difficulty.title()}\n"
                    f"💡 Hints: {game.hints_used}\n"
                    f"❌ Errors: {game.errors}\n"
                    f"⭐ Points: {score}\n\n"
                    f"Use /stats to see your total!"
                )
                await query.message.reply_text(win_msg, parse_mode=ParseMode.MARKDOWN)
            
            await send_game_image(query, game, is_callback=True)
        else:
            await query.answer(f"❌ {msg}", show_alert=True)


if __name__ == "__main__":
    logger.info("🚀 Axiom Sudoku Bot starting...")
    logger.info(f" Redis: {'Connected' if redis_client else 'In-Memory'}")
    try:
        app.run()
    except KeyboardInterrupt:
        logger.info("🛑 Stopped by user")
    except Exception as e:
        logger.critical(f" Fatal: {e}")
        sys.exit(1)
