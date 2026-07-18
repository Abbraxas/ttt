import os
import json
import random
import logging
from datetime import datetime
from typing import Dict, Optional, Tuple

from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery, InputMediaPhoto
from pyrogram.enums import ButtonStyle, ParseMode
from PIL import Image, ImageDraw, ImageFont
import redis
from dotenv import load_dotenv
import io

load_dotenv()

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

API_ID = int(os.getenv("API_ID"))
API_HASH = os.getenv("API_HASH")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
REDIS_URL = os.getenv("REDIS_URL")
MAX_HINTS = 5
MAX_ERRORS = 10

app = Client("sudoku_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

try:
    redis_client = redis.from_url(REDIS_URL)
    redis_client.ping()
    logger.info("✅ Connected to Redis")
except:
    redis_client = None
    logger.warning("⚠️ Redis not available")

user_games: Dict[int, dict] = {}


class SudokuImageGenerator:
    def __init__(self):
        self.cell_size = 45
        self.grid_size = 9
        self.border = 3
        self.thick_border = 4
        
    def create_sudoku_image(self, puzzle: list, filled_cells: dict = None) -> io.BytesIO:
        if filled_cells is None:
            filled_cells = {}
        
        width = self.cell_size * self.grid_size + self.border * 2
        height = self.cell_size * self.grid_size + self.border * 2 + 100
        
        img = Image.new('RGB', (width, height), color='#0e1a23')
        draw = ImageDraw.Draw(img)
        
        try:
            font_large = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 24)
        except:
            font_large = ImageFont.load_default()
        
        draw.text((width // 2 - 50, 15), "SUDOKU", fill='#00d9ff', font=font_large)
        
        grid_start_x = self.border
        grid_start_y = self.border + 80
        
        for i in range(self.grid_size):
            for j in range(self.grid_size):
                x1 = grid_start_x + j * self.cell_size
                y1 = grid_start_y + i * self.cell_size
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
        self.image_gen = SudokuImageGenerator()
    
    def generate_puzzle(self):
        self.solution = self._generate_complete_grid()
        self.puzzle = [row[:] for row in self.solution]
        
        holes = {'easy': 35, 'medium': 45, 'hard': 55, 'expert': 64}.get(self.difficulty, 45)
        positions = [(i, j) for i in range(9) for j in range(9)]
        random.shuffle(positions)
        
        for i, j in positions[:holes]:
            self.puzzle[i][j] = 0
        
        self.initial_puzzle = [row[:] for row in self.puzzle]
    
    def _generate_complete_grid(self) -> list:
        base = [
            [1, 2, 3, 4, 5, 6, 7, 8, 9], [4, 5, 6, 7, 8, 9, 1, 2, 3], [7, 8, 9, 1, 2, 3, 4, 5, 6],
            [2, 3, 1, 5, 6, 4, 8, 9, 7], [5, 6, 4, 8, 9, 7, 2, 3, 1], [8, 9, 7, 2, 3, 1, 5, 6, 4],
            [3, 1, 2, 6, 4, 5, 9, 7, 8], [6, 4, 5, 9, 7, 8, 3, 1, 2], [9, 7, 8, 3, 1, 2, 6, 4, 5]
        ]
        grid = [row[:] for row in base]
        
        for _ in range(10):
            band = random.randint(0, 2)
            r1, r2 = band * 3 + random.randint(0, 2), band * 3 + random.randint(0, 2)
            grid[r1], grid[r2] = grid[r2], grid[r1]
            
            stack = random.randint(0, 2)
            c1, c2 = stack * 3 + random.randint(0, 2), stack * 3 + random.randint(0, 2)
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
        if self.solution[row][col] != num:
            self.errors += 1
            return False, "Wrong!"
        
        self.puzzle[row][col] = num
        self.filled_cells[(row, col)] = num
        
        if self.is_complete():
            self.completed = True
            return True, "🎉 COMPLETED!"
        return True, "✅"
    
    def is_complete(self) -> bool:
        for i in range(9):
            for j in range(9):
                if self.puzzle[i][j] != self.solution[i][j]:
                    return False
        return True
    
    def get_hint(self):
        empty_cells = [(i, j) for i in range(9) for j in range(9) if self.puzzle[i][j] == 0]
        if not empty_cells:
            return None, "No empty cells!"
        
        row, col = random.choice(empty_cells)
        correct_num = self.solution[row][col]
        self.puzzle[row][col] = correct_num
        self.filled_cells[(row, col)] = correct_num
        self.hints_used += 1
        return (row, col, correct_num), f"Hint: ({row+1},{col+1}) = {correct_num}"


def create_button_grid(game: SudokuGame) -> list:
    keyboard = []
    
    # 9x9 grid - NO separators between rows
    for i in range(9):
        row_buttons = []
        for j in range(9):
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
    
    # ONE separator line
    keyboard.append([InlineKeyboardButton("─────────────", callback_data="sep_main")])
    
    # Number buttons 1-9 (Blue)
    number_row = [InlineKeyboardButton(f"{num}", callback_data=f"n{num}", style=ButtonStyle.PRIMARY) for num in range(1, 10)]
    keyboard.append(number_row)
    
    # Hint and New Game
    keyboard.append([
        InlineKeyboardButton("💡 Hint", callback_data="hint", style=ButtonStyle.SUCCESS),
        InlineKeyboardButton(" New", callback_data="newgame", style=ButtonStyle.DANGER)
    ])
    
    return keyboard


async def send_game_image(message_or_query, game: SudokuGame, is_callback: bool = False):
    img_bytes = game.image_gen.create_sudoku_image(puzzle=game.initial_puzzle, filled_cells=game.filled_cells)
    keyboard = create_button_grid(game)
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    # SHORT caption
    caption = (
        f"🎮 *Sudoku* ({game.difficulty.title()})\n"
        f"👤 Player: {game.starter_name}\n"
        f"💡 {MAX_HINTS - game.hints_used} | ❌ {game.errors}/{MAX_ERRORS}"
    )
    
    if is_callback:
        await message_or_query.edit_message_media(
            media=InputMediaPhoto(media=img_bytes, caption=caption, parse_mode=ParseMode.MARKDOWN),
            reply_markup=reply_markup
        )
    else:
        await message_or_query.reply_photo(photo=img_bytes, caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.MARKDOWN)


@app.on_message(filters.command("start"))
async def start_cmd(client: Client, message: Message):
    await message.reply_text("🎮 Sudoku Bot\n/new - Start game\n/easy /medium /hard /expert", parse_mode=ParseMode.MARKDOWN)


@app.on_message(filters.command(["new", "easy", "medium", "hard", "expert"]))
async def new_game_cmd(client: Client, message: Message):
    cmd = message.command[0].lower()
    difficulty = 'medium' if cmd == 'new' else cmd
    
    user_id = message.from_user.id
    starter_name = message.from_user.mention
    
    game = SudokuGame(user_id, user_id, starter_name, difficulty)
    game.generate_puzzle()
    user_games[user_id] = {'game': game, 'starter_id': user_id}
    
    if redis_client:
        try:
            redis_client.setex(f"game:{user_id}", 3600, json.dumps({
                'starter_id': user_id, 'starter_name': starter_name,
                'puzzle': game.puzzle, 'solution': game.solution,
                'difficulty': difficulty, 'hints': game.hints_used,
                'errors': game.errors, 'filled_cells': {f"{k[0]},{k[1]}": v for k, v in game.filled_cells.items()}
            }))
        except Exception as e:
            logger.error(f"Redis error: {e}")
    
    await send_game_image(message, game, is_callback=False)


@app.on_message(filters.command("hint"))
async def hint_cmd(client: Client, message: Message):
    user_id = message.from_user.id
    if user_id not in user_games:
        return await message.reply_text("❌ No game!")
    
    if user_games[user_id]['starter_id'] != user_id:
        return await message.reply_text(" Not your game!")
    
    game = user_games[user_id]['game']
    if game.hints_used >= MAX_HINTS:
        return await message.reply_text("⛔ No hints!")
    
    _, msg = game.get_hint()
    await message.reply_text(msg)
    await send_game_image(message, game, is_callback=False)


@app.on_callback_query(filters.regex(r"^(c\d{2}|n\d|hint|newgame|sep)"))
async def button_callback(client: Client, query: CallbackQuery):
    user_id = query.from_user.id
    
    if user_id not in user_games:
        return await query.answer("❌ No active game!", show_alert=True)
    
    game_data = user_games[user_id]
    
    # Only game starter can play
    if game_data['starter_id'] != user_id:
        return await query.answer("❌ This is not your game!", show_alert=True)
    
    game = game_data['game']
    data = query.data
    
    if data.startswith("c") and len(data) == 3:
        row, col = int(data[1]), int(data[2])
        if game.initial_puzzle[row][col] != 0:
            return await query.answer("🔒 Fixed cell!", show_alert=True)
        
        game.selected_cell = (row, col)
        await query.answer(f"Selected: ({row+1},{col+1})\nTap a number!")
        
    elif data.startswith("n"):
        if game.selected_cell is None:
            return await query.answer("⚠️ First tap 🔴 cell!", show_alert=True)
        
        num = int(data[1])
        row, col = game.selected_cell
        success, msg = game.fill_cell(row, col, num)
        
        if success:
            await query.answer(msg)
            game.selected_cell = None
            
            if game.completed:
                await query.message.reply_text(f" *Solved!* Score: {game.calculate_score()}", parse_mode=ParseMode.MARKDOWN)
            
            await send_game_image(query.message, game, is_callback=True)
        else:
            await query.answer(f"❌ {msg}", show_alert=True)
            
    elif data == "hint":
        if game.hints_used >= MAX_HINTS:
            return await query.answer("⛔ No hints!", show_alert=True)
        _, msg = game.get_hint()
        await query.answer(msg)
        await send_game_image(query.message, game, is_callback=True)
        
    elif data == "newgame":
        await query.answer("Use /new to start")
        
    elif data.startswith("sep"):
        await query.answer()


if __name__ == "__main__":
    if not BOT_TOKEN:
        logger.error("❌ BOT_TOKEN not found!")
        exit(1)
    
    logger.info("🤖 Sudoku Bot starting...")
    app.run()
