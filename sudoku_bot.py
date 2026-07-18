#!/usr/bin/env python3
"""
Sudoku Telegram Bot
A production-ready Sudoku game bot for Telegram
"""

import os
import sys
import json
import random
import logging
import copy
from datetime import datetime
from typing import Dict, Optional, Tuple

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)
from openai import OpenAI
from flask import Flask, request
import redis

from config import Config

# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Initialize Flask for Heroku
app = Flask(__name__)
app.config['SECRET_KEY'] = Config.SECRET_KEY

# Initialize OpenAI
client = OpenAI(api_key=Config.OPENAI_API_KEY)

# Initialize Redis (optional)
try:
    redis_client = redis.from_url(Config.REDIS_URL)
    redis_client.ping()
    logger.info("Connected to Redis")
except:
    redis_client = None
    logger.warning("Redis not available, using in-memory storage")

# Game storage
user_games: Dict[int, 'SudokuGame'] = {}


class SudokuGame:
    """Sudoku Game Class"""
    
    def __init__(self, user_id: int, difficulty: str = 'medium'):
        self.user_id = user_id
        self.difficulty = difficulty
        self.puzzle = []
        self.solution = []
        self.initial_puzzle = []
        self.selected_cell: Optional[Tuple[int, int]] = None
        self.hints_used = 0
        self.errors = 0
        self.completed = False
        self.started_at = datetime.now()
    
    def generate_puzzle(self) -> bool:
        """Generate Sudoku puzzle programmatically (No OpenAI needed)"""
        import random
        
        # Generate complete solved grid
        self.solution = self._generate_complete_grid()
        
        # Create puzzle by removing numbers
        self.puzzle = [row[:] for row in self.solution]  # Copy solution
        
        # Difficulty-based holes to create
        holes = {
            'easy': 35,
            'medium': 45,
            'hard': 55,
            'expert': 64
        }.get(self.difficulty, 45)
        
        # Remove numbers randomly
        positions = [(i, j) for i in range(9) for j in range(9)]
        random.shuffle(positions)
        
        for i, j in positions[:holes]:
            self.puzzle[i][j] = 0
        
        self.initial_puzzle = [row[:] for row in self.puzzle]
        
        logger.info(f"Generated {self.difficulty} puzzle programmatically")
        return True
    
    def _generate_complete_grid(self) -> list:
        """Generate a complete valid Sudoku grid"""
        import random
        
        # Base pattern
        base = [
            [1, 2, 3, 4, 5, 6, 7, 8, 9],
            [4, 5, 6, 7, 8, 9, 1, 2, 3],
            [7, 8, 9, 1, 2, 3, 4, 5, 6],
            [2, 3, 1, 5, 6, 4, 8, 9, 7],
            [5, 6, 4, 8, 9, 7, 2, 3, 1],
            [8, 9, 7, 2, 3, 1, 5, 6, 4],
            [3, 1, 2, 6, 4, 5, 9, 7, 8],
            [6, 4, 5, 9, 7, 8, 3, 1, 2],
            [9, 7, 8, 3, 1, 2, 6, 4, 5]
        ]
        
        # Shuffle rows within bands
        grid = [row[:] for row in base]
        
        # Random swaps
        for _ in range(10):
            # Swap two rows in same band
            band = random.randint(0, 2)
            row1 = band * 3 + random.randint(0, 2)
            row2 = band * 3 + random.randint(0, 2)
            grid[row1], grid[row2] = grid[row2], grid[row1]
            
            # Swap two columns in same stack
            stack = random.randint(0, 2)
            col1 = stack * 3 + random.randint(0, 2)
            col2 = stack * 3 + random.randint(0, 2)
            for i in range(9):
                grid[i][col1], grid[i][col2] = grid[i][col2], grid[i][col1]
        
        # Shuffle numbers (1-9 mapping)
        nums = list(range(1, 10))
        random.shuffle(nums)
        for i in range(9):
            for j in range(9):
                grid[i][j] = nums[grid[i][j] - 1]
        
        return grid
    
    def _get_fallback_puzzle(self) -> list:
        """Fallback puzzle if AI fails"""
        return [
            [5,3,0,0,7,0,0,0,0],
            [6,0,0,1,9,5,0,0,0],
            [0,9,8,0,0,0,0,6,0],
            [8,0,0,0,6,0,0,0,3],
            [4,0,0,8,0,3,0,0,1],
            [7,0,0,0,2,0,0,0,6],
            [0,6,0,0,0,0,2,8,0],
            [0,0,0,4,1,9,0,0,5],
            [0,0,0,0,8,0,0,7,9]
        ]
    
    def _get_fallback_solution(self) -> list:
        """Fallback solution"""
        return [
            [5,3,4,6,7,8,9,1,2],
            [6,7,2,1,9,5,3,4,8],
            [1,9,8,3,4,2,5,6,7],
            [8,5,9,7,6,1,4,2,3],
            [4,2,6,8,5,3,7,9,1],
            [7,1,3,9,2,4,8,5,6],
            [9,6,1,5,3,7,2,8,4],
            [2,8,7,4,1,9,6,3,5],
            [3,4,5,2,8,6,1,7,9]
        ]
    
    def fill_cell(self, row: int, col: int, num: int) -> Tuple[bool, str]:
        """Fill a cell with number"""
        if self.puzzle[row][col] != 0:
            return False, "Cell already filled!"
        
        if self.solution[row][col] != num:
            self.errors += 1
            return False, f"Wrong! Correct number is not {num}"
        
        self.puzzle[row][col] = num
        
        if self.is_complete():
            self.completed = True
            return True, "🎉 PUZZLE COMPLETED!"
        
        return True, f"✅ Cell ({row+1},{col+1}) = {num}"
    
    def is_complete(self) -> bool:
        """Check if puzzle is solved"""
        for i in range(9):
            for j in range(9):
                if self.puzzle[i][j] != self.solution[i][j]:
                    return False
        return True
    
    def get_hint(self) -> Tuple[Optional[Tuple], str]:
        """Get a hint"""
        empty_cells = [
            (i, j) for i in range(9) for j in range(9)
            if self.puzzle[i][j] == 0
        ]
        
        if not empty_cells:
            return None, "No empty cells!"
        
        row, col = random.choice(empty_cells)
        correct_num = self.solution[row][col]
        self.puzzle[row][col] = correct_num
        self.hints_used += 1
        
        return (row, col, correct_num), f"Hint: ({row+1},{col+1}) = {correct_num}"
    
    def calculate_score(self) -> int:
        """Calculate final score"""
        base_score = 1000
        hint_penalty = self.hints_used * 50
        error_penalty = self.errors * 20
        
        difficulty_multiplier = {
            'easy': 1,
            'medium': 2,
            'hard': 3,
            'expert': 4
        }
        
        score = (base_score - hint_penalty - error_penalty) * difficulty_multiplier.get(self.difficulty, 1)
        return max(0, score)
    
    def get_grid_text(self) -> str:
        """Get text representation of grid"""
        display = "┌───────────────┐\n"
        for i in range(9):
            row_str = "│ "
            for j in range(9):
                num = self.puzzle[i][j]
                if num == 0:
                    row_str += ". "  # <-- YAHAN CHANGE KIYA: '_' ki jagah '.'
                else:
                    row_str += f"{num} "
                if (j + 1) % 3 == 0 and j < 8:
                    row_str += "│ "
            row_str += " │"
            display += row_str + "\n"
            if (i + 1) % 3 == 0 and i < 8:
                display += "├───────┼───────┼───────┤\n"
        display += "└───────────────┘"
        return display


# Bot Command Handlers
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send welcome message"""
    welcome_text = (
        "🎮 *SUDOKU MASTER BOT*\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "🧩 Welcome to the ultimate Sudoku experience!\n\n"
        "*How to Play:*\n"
        "1. Start a game with /new\n"
        "2. Tap any empty cell [__]\n"
        "3. Select a number (1-9)\n"
        "4. Complete the grid!\n\n"
        "*Commands:*\n"
        "/new - Start new game (medium)\n"
        "/easy - Easy puzzle\n"
        "/medium - Medium puzzle\n"
        "/hard - Hard puzzle\n"
        "/expert - Expert puzzle\n"
        "/hint - Get a hint\n"
        "/solve - Show solution\n"
        "/stats - Your statistics\n"
        "/help - Show this message\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Ready to challenge your brain? 🧠"
    )
    
    await update.message.reply_text(welcome_text, parse_mode='Markdown')


async def new_game(update: Update, context: ContextTypes.DEFAULT_TYPE, difficulty: str = 'medium') -> None:
    """Start a new game"""
    user_id = update.effective_user.id
    
    # Create new game
    game = SudokuGame(user_id, difficulty)
    game.generate_puzzle()
    user_games[user_id] = game
    
    # Save to Redis if available
    if redis_client:
        try:
            redis_client.setex(
                f"game:{user_id}",
                3600,
                json.dumps({
                    'puzzle': game.puzzle,
                    'solution': game.solution,
                    'initial': game.initial_puzzle,
                    'difficulty': difficulty,
                    'hints': game.hints_used,
                    'errors': game.errors
                })
            )
        except Exception as e:
            logger.error(f"Redis save error: {e}")
    
    # Send grid
    await send_game_grid(update, context, game)
    
    await update.message.reply_text(
        f"🎮 *Game Started!*\n"
        f"Difficulty: {difficulty.title()}\n"
        f"Tap a cell, then choose a number!\n\n"
        f"💡 Hints: {Config.MAX_HINTS - game.hints_used} left",
        parse_mode='Markdown'
    )


async def start_easy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await new_game(update, context, 'easy')

async def start_medium(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await new_game(update, context, 'medium')

async def start_hard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await new_game(update, context, 'hard')

async def start_expert(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await new_game(update, context, 'expert')


async def send_game_grid(update: Update, context: ContextTypes.DEFAULT_TYPE, game: SudokuGame) -> None:
    """Send game grid with inline buttons"""
    keyboard = []
    
    # Grid buttons
    for i in range(9):
        row = []
        for j in range(9):
            num = game.puzzle[i][j]
            cell_id = f"c{i}{j}"
            
            if num == 0:
                btn = InlineKeyboardButton("_", callback_data=cell_id)
            else:
                btn = InlineKeyboardButton(str(num), callback_data=cell_id)
            row.append(btn)
        keyboard.append(row)
        
        if (i + 1) % 3 == 0 and i < 8:
            keyboard.append([InlineKeyboardButton("───┼───┼───", callback_data="sep")])
    
    # Number buttons
    keyboard.append([InlineKeyboardButton("━━━━━━", callback_data="sep2")])
    num_row = [InlineKeyboardButton(str(n), callback_data=f"n{n}") for n in range(1, 10)]
    keyboard.append(num_row)
    
    # Control buttons
    keyboard.append([
        InlineKeyboardButton("💡 Hint", callback_data="hint"),
        InlineKeyboardButton("🔄 New", callback_data="newgame")
    ])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    caption = (
        f"🧩 *SUDOKU* ({game.difficulty.title()})\n"
        f"Hints: {Config.MAX_HINTS - game.hints_used} | "
        f"Errors: {game.errors}/{Config.MAX_ERRORS}\n"
        f"Tap a cell, then a number!"
    )
    
    try:
        if hasattr(update, 'callback_query') and update.callback_query:
            await update.callback_query.edit_message_text(
                text=caption + "\n\n" + game.get_grid_text(),
                reply_markup=reply_markup,
                parse_mode='Markdown'
            )
        else:
            await update.message.reply_text(
                text=caption + "\n\n" + game.get_grid_text(),
                reply_markup=reply_markup,
                parse_mode='Markdown'
            )
    except Exception as e:
        logger.error(f"Error sending grid: {e}")


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle inline button clicks"""
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    
    if user_id not in user_games:
        await query.answer("No active game! Use /new")
        return
    
    game = user_games[user_id]
    data = query.data
    
    if data.startswith("c") and len(data) == 3:
        # Cell selected
        row = int(data[1])
        col = int(data[2])
        
        if game.initial_puzzle[row][col] != 0:
            await query.answer("Fixed cell!", show_alert=True)
            return
        
        game.selected_cell = (row, col)
        await query.answer(f"Selected: Row {row+1}, Col {col+1}")
        await send_game_grid(update, context, game)
    
    elif data.startswith("n"):
        # Number selected
        if game.selected_cell is None:
            await query.answer("Select a cell first!", show_alert=True)
            return
        
        num = int(data[1])
        row, col = game.selected_cell
        
        success, msg = game.fill_cell(row, col, num)
        
        if success:
            await query.answer(msg)
            game.selected_cell = None
            
            if game.completed:
                score = game.calculate_score()
                await query.message.reply_text(
                    f" *CONGRATULATIONS!*\n\n"
                    f"✅ Puzzle Solved!\n"
                    f"📊 Difficulty: {game.difficulty.title()}\n"
                    f"💡 Hints used: {game.hints_used}\n"
                    f"❌ Errors: {game.errors}\n"
                    f"⭐ Score: {score}\n\n"
                    f"Play again: /new",
                    parse_mode='Markdown'
                )
            
            await send_game_grid(update, context, game)
        else:
            await query.answer(f"❌ {msg}", show_alert=True)
    
    elif data == "hint":
        if game.hints_used >= Config.MAX_HINTS:
            await query.answer("No hints left!", show_alert=True)
            return
        
        hint_data, msg = game.get_hint()
        await query.answer(msg)
        await send_game_grid(update, context, game)
    
    elif data == "newgame":
        await query.message.reply_text("Starting new game... Use /new")


async def hint_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Provide hint"""
    user_id = update.effective_user.id
    
    if user_id not in user_games:
        await update.message.reply_text("No active game!")
        return
    
    game = user_games[user_id]
    
    if game.hints_used >= Config.MAX_HINTS:
        await update.message.reply_text(" No hints remaining!")
        return
    
    _, msg = game.get_hint()
    await update.message.reply_text(f"💡 {msg}")


async def solve_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show solution"""
    user_id = update.effective_user.id
    
    if user_id not in user_games:
        await update.message.reply_text("No active game!")
        return
    
    game = user_games[user_id]
    game.puzzle = copy.deepcopy(game.solution)
    
    await update.message.reply_text(
        "📋 *SOLUTION:*\n\n" + game.get_grid_text(),
        parse_mode='Markdown'
    )


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show user statistics"""
    user_id = update.effective_user.id
    
    if redis_client:
        try:
            stats = redis_client.hgetall(f"stats:{user_id}")
            if stats:
                stats_text = (
                    f"📊 *Your Statistics*\n\n"
                    f"Games Played: {stats.get(b'played', b'0').decode()}\n"
                    f"Games Won: {stats.get(b'won', b'0').decode()}\n"
                    f"Total Hints: {stats.get(b'hints', b'0').decode()}\n"
                    f"Best Score: {stats.get(b'best', b'0').decode()}"
                )
                await update.message.reply_text(stats_text, parse_mode='Markdown')
                return
        except:
            pass
    
    await update.message.reply_text("📊 No statistics available yet!")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show help"""
    await start(update, context)


# Flask routes for Heroku
@app.route('/')
def index():
    return "🎮 Sudoku Bot is running!"

@app.route('/webhook', methods=['POST'])
def webhook():
    """Handle webhook updates"""
    update = Update.de_json(request.get_json(), application.bot)
    application.process_update(update)
    return 'ok'

@app.route('/set-webhook', methods=['GET'])
def set_webhook():
    """Set webhook URL"""
    from telegram import Bot
    bot = Bot(token=Config.TELEGRAM_BOT_TOKEN)
    
    webhook_url = request.args.get('url')
    if webhook_url:
        bot.set_webhook(webhook_url)
        return f"Webhook set to: {webhook_url}"
    return "Please provide ?url=your_webhook_url"


def main() -> None:
    """Main function"""
    # Validate config
    try:
        Config.validate()
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        sys.exit(1)
    
    # Create application
    application = Application.builder().token(Config.TELEGRAM_BOT_TOKEN).build()
    
    # Add handlers
    application.add_handler(CommandHandler('start', start))
    application.add_handler(CommandHandler('new', lambda u, c: new_game(u, c, 'medium')))
    application.add_handler(CommandHandler('easy', start_easy))
    application.add_handler(CommandHandler('medium', start_medium))
    application.add_handler(CommandHandler('hard', start_hard))
    application.add_handler(CommandHandler('expert', start_expert))
    application.add_handler(CommandHandler('hint', hint_command))
    application.add_handler(CommandHandler('solve', solve_command))
    application.add_handler(CommandHandler('stats', stats_command))
    application.add_handler(CommandHandler('help', help_command))
    application.add_handler(CallbackQueryHandler(button_handler))
    
    logger.info("🤖 Sudoku Bot starting...")
    
    # Run bot
    if Config.ENVIRONMENT == 'production':
        # Heroku webhook mode
        application.run_webhook(
            listen='0.0.0.0',
            port=Config.PORT,
            webhook_url=None  # Set via /set-webhook
        )
    else:
        # Local polling mode
        application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()
