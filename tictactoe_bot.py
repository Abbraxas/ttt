import os
import logging
import time
import random
from typing import Dict, Optional, Tuple, List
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

# Game Storage
active_games: Dict[int, dict] = {}
player_sessions: Dict[int, int] = {}

class TicTacToeGame:
    def __init__(self, chat_id: int, player1_id: int, player1_name: str, mode: str = "friend", msg_id: Optional[int] = None):
        self.chat_id = chat_id
        self.msg_id = msg_id
        self.board = [''] * 9
        self.player1 = {
            'id': player1_id,
            'name': player1_name,
            'symbol': 'X',
            'wins': 0
        }
        self.player2 = {
            'id': None if mode == "friend" else 999999,  # Bot ID
            'name': None if mode == "friend" else "Axiom",
            'symbol': 'O',
            'wins': 0
        }
        self.mode = mode  # "friend" or "ai"
        self.current_turn = 'X'
        self.winner = None
        self.game_over = False
        self.moves_count = 0
        self.created_at = time.time()
    
    def is_valid_move(self, position: int) -> bool:
        return 0 <= position < 9 and self.board[position] == ''
    
    def make_move(self, position: int, symbol: str) -> Tuple[bool, str]:
        if not self.is_valid_move(position):
            return False, "Cell already filled!"
        
        self.board[position] = symbol
        self.moves_count += 1
        
        if self.check_winner(symbol):
            self.winner = symbol
            self.game_over = True
            winner_name = self.player1['name'] if symbol == 'X' else self.player2['name']
            if symbol == 'X':
                self.player1['wins'] += 1
            else:
                self.player2['wins'] += 1
            return True, f"{winner_name} WINS!"
        
        if self.moves_count == 9:
            self.game_over = True
            self.current_turn = 'O' if symbol == 'X' else 'X'
            return True, "Game Draw!"
        
        self.current_turn = 'O' if symbol == 'X' else 'X'
        return True, "Move successful!"
    
    def check_winner(self, symbol: str) -> bool:
        winning_combinations = [
            [0, 1, 2], [3, 4, 5], [6, 7, 8],
            [0, 3, 6], [1, 4, 7], [2, 5, 8],
            [0, 4, 8], [2, 4, 6]
        ]
        return any(all(self.board[pos] == symbol for pos in combo) for combo in winning_combinations)
    
    def get_current_player(self) -> dict:
        return self.player1 if self.current_turn == 'X' else self.player2
    
    def get_best_move(self) -> int:
        """Smart AI move selection"""
        # Try to win
        for pos in range(9):
            if self.is_valid_move(pos):
                self.board[pos] = 'O'
                if self.check_winner('O'):
                    self.board[pos] = ''
                    return pos
                self.board[pos] = ''
        
        # Block opponent
        for pos in range(9):
            if self.is_valid_move(pos):
                self.board[pos] = 'X'
                if self.check_winner('X'):
                    self.board[pos] = ''
                    return pos
                self.board[pos] = ''
        
        # Take center
        if self.is_valid_move(4):
            return 4
        
        # Take corners
        corners = [0, 2, 6, 8]
        random.shuffle(corners)
        for corner in corners:
            if self.is_valid_move(corner):
                return corner
        
        # Take any available
        available = [i for i in range(9) if self.is_valid_move(i)]
        return random.choice(available) if available else -1

def create_game_keyboard(game: TicTacToeGame) -> InlineKeyboardMarkup:
    """Create keyboard with custom colors: X=Red, O=Green, Empty=Transparent"""
    keyboard = []
    
    for row in range(3):
        buttons_row = []
        for col in range(3):
            position = row * 3 + col
            cell_value = game.board[position]
            
            # Determine button text and style
            if cell_value == 'X':
                button_text = ""
                button_style = ButtonStyle.DANGER  # Red for X
            elif cell_value == 'O':
                button_text = "⭕"
                button_style = ButtonStyle.SUCCESS  # Green for O
            else:
                button_text = "·"
                button_style = ButtonStyle.PRIMARY  # Blue/Transparent for empty
            
            button = InlineKeyboardButton(
                text=button_text,
                callback_data=f"cell_{position}",
                style=button_style
            )
            buttons_row.append(button)
        
        keyboard.append(buttons_row)
    
    # Status row
    if game.game_over:
        if game.winner:
            winner_name = game.player1['name'] if game.winner == 'X' else game.player2['name']
            status_text = f"{winner_name} Wins!"
        else:
            status_text = "Game Draw!"
    else:
        current_player = game.get_current_player()
        if current_player['name']:
            symbol_emoji = "" if current_player['symbol'] == 'X' else ""
            status_text = f"{current_player['name']}'s Turn {symbol_emoji}"
        else:
            status_text = "Waiting for Player 2..."
    
    keyboard.append([InlineKeyboardButton(status_text, callback_data="status_info", style=ButtonStyle.DANGER)])
    
    # Control buttons
    if game.player2['id'] and (game.mode == "ai" or game.player2['id'] is not None):
        keyboard.append([
            InlineKeyboardButton("🔄 New Game", callback_data="new_game", style=ButtonStyle.PRIMARY),
            InlineKeyboardButton("📊 Stats", callback_data="view_stats", style=ButtonStyle.PRIMARY)
        ])
    
    return InlineKeyboardMarkup(keyboard)

def get_mode_keyboard() -> InlineKeyboardMarkup:
    """Create mode selection keyboard"""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("👥 Play with Friend", callback_data="mode_friend", style=ButtonStyle.SUCCESS)],
        [InlineKeyboardButton("🤖 Play with Axiom", callback_data="mode_ai", style=ButtonStyle.PRIMARY)]
    ])

def get_game_caption(game: TicTacToeGame) -> str:
    """Generate caption with HTML formatting"""
    if game.mode == "ai":
        player1_mention = f"<a href='tg://user?id={game.player1['id']}'>{game.player1['name']}</a>"
        player2_mention = "🤖 <b>Axiom (AI)</b>"
    else:
        player1_mention = f"<a href='tg://user?id={game.player1['id']}'>{game.player1['name']}</a>"
        player2_mention = f"<a href='tg://user?id={game.player2['id']}'>{game.player2['name']}</a>" if game.player2['name'] else "Waiting..."
    
    mode_text = " AI Mode" if game.mode == "ai" else "👥 Friend Mode"
    
    caption = (
        f"{mode_text}\n\n"
        f"❌ <b>Player 1:</b> {player1_mention}\n"
        f"⭕ <b>Player 2:</b> {player2_mention}\n\n"
    )
    
    if game.game_over:
        if game.winner:
            winner_name = game.player1['name'] if game.winner == 'X' else game.player2['name']
            caption += f"🏆 <b>{winner_name} WINS!</b>\n\n"
            caption += f"P1 Wins: {game.player1['wins']} | P2 Wins: {game.player2['wins']}"
        else:
            caption += "🤝 <b>Game Draw!</b>\n\n"
            caption += f"📊 P1 Wins: {game.player1['wins']} | P2 Wins: {game.player2['wins']}"
    else:
        current_player = game.get_current_player()
        if current_player['name']:
            caption += f"⏳ <b>{current_player['name']}'s Turn</b>\n"
            if game.mode == "ai" and current_player['symbol'] == 'O':
                caption += "Axiom is thinking..."
            else:
                caption += "Tap a button to play!"
        else:
            caption += "<b>Type /join to play!</b>"
    
    return caption

async def send_game_message(chat_id: int, game: TicTacToeGame):
    """Send or update game message"""
    caption = get_game_caption(game)
    keyboard = create_game_keyboard(game)
    
    try:
        if game.msg_id:
            await app.edit_message_text(
                chat_id=chat_id,
                message_id=game.msg_id,
                text=caption,
                reply_markup=keyboard,
                parse_mode=ParseMode.HTML
            )
        else:
            msg = await app.send_message(
                chat_id=chat_id,
                text=caption,
                reply_markup=keyboard,
                parse_mode=ParseMode.HTML
            )
            game.msg_id = msg.id
            return msg
    except Exception as e:
        logger.error(f"Send/update error: {e}")
        msg = await app.send_message(
            chat_id=chat_id,
            text=caption,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )
        game.msg_id = msg.id
        return msg

async def make_ai_move(chat_id: int, game: TicTacToeGame):
    """AI makes its move"""
    if game.game_over or game.current_turn != 'O' or game.mode != "ai":
        return
    
    await app.send_chat_action(chat_id, "typing")
    
    # Small delay for realism
    import asyncio
    await asyncio.sleep(1)
    
    best_move = game.get_best_move()
    if best_move >= 0:
        success, msg = game.make_move(best_move, 'O')
        if success:
            await send_game_message(chat_id, game)

@app.on_message(filters.command("start"))
async def start_command(client: Client, message: Message):
    help_text = (
        "<b>Tic-Tac-Toe Bot</b>\n\n"
        "<b>Welcome!</b>\n\n"
        "<b>Commands:</b>\n"
        "/newttt - Create a new game\n"
        "/join - Join existing game\n"
        "/mygame - Check your game\n"
        "/stats - View statistics\n"
        "/help - Show help\n\n"
        "<b>Features:</b>\n"
        "• Play with friends or AI\n"
        "• Custom colored buttons\n"
        "• Track your wins\n\n"
        "Use /newttt to start playing!"
    )
    await message.reply_text(help_text, parse_mode=ParseMode.HTML)

@app.on_message(filters.command("newttt"))
async def new_game_command(client: Client, message: Message):
    """Show mode selection"""
    chat_id = message.chat.id
    
    if chat_id in active_games:
        existing = active_games[chat_id]
        if existing.player1['id'] == message.from_user.id or (existing.player2['id'] and existing.player2['id'] == message.from_user.id):
            return await message.reply("⛔ You already have an active game!", parse_mode=ParseMode.MARKDOWN)
    
    await message.reply(
        "<b>🎮 Select Game Mode:</b>\n\n"
        "Choose how you want to play:",
        reply_markup=get_mode_keyboard(),
        parse_mode=ParseMode.HTML
    )

@app.on_callback_query(filters.regex("^mode_(friend|ai)$"))
async def mode_selection(client: Client, query: CallbackQuery):
    """Handle mode selection"""
    chat_id = query.message.chat.id
    mode = query.data.split("_")[1]
    
    player_name = query.from_user.first_name
    game = TicTacToeGame(chat_id, query.from_user.id, player_name, mode)
    active_games[chat_id] = game
    player_sessions[query.from_user.id] = chat_id
    
    await query.message.delete()
    await send_game_message(chat_id, game)
    
    # If AI mode, send info
    if mode == "ai":
        await query.message.reply(
            " <b>Playing with Axiom!</b>\n\n"
            "You are X, Axiom is O.\n"
            "You go first! Good luck!",
            parse_mode=ParseMode.HTML
        )

@app.on_message(filters.command("join"))
async def join_game_command(client: Client, message: Message):
    """Join as Player 2 (only for friend mode)"""
    chat_id = message.chat.id
    
    if chat_id not in active_games:
        return await message.reply("No active game! Use /newttt", parse_mode=ParseMode.MARKDOWN)
    
    game = active_games[chat_id]
    
    if game.mode == "ai":
        return await message.reply("⛔ This is an AI game! Use /newttt to create a friend game.", parse_mode=ParseMode.MARKDOWN)
    
    if game.player2['id']:
        return await message.reply("⛔ Game already full!", parse_mode=ParseMode.MARKDOWN)
    
    if message.from_user.id == game.player1['id']:
        return await message.reply("⛔ You created this game!", parse_mode=ParseMode.MARKDOWN)
    
    game.player2['id'] = message.from_user.id
    game.player2['name'] = message.from_user.first_name
    player_sessions[message.from_user.id] = chat_id
    
    await message.reply(
        f"✅ <b>{message.from_user.first_name} joined!</b>\n\n"
        f"🎮 Game Started! {game.player1['name']} goes first!",
        parse_mode=ParseMode.HTML
    )
    
    await send_game_message(chat_id, game)

@app.on_callback_query(filters.regex(r"^cell_(\d+)$"))
async def cell_callback(client: Client, query: CallbackQuery):
    """Handle cell moves"""
    chat_id = query.message.chat.id
    
    if chat_id not in active_games:
        return await query.answer("Game not found!", show_alert=True)
    
    game = active_games[chat_id]
    position = int(query.data.split("_")[1])
    
    if game.game_over:
        return await query.answer("Game is over!", show_alert=True)
    
    if game.mode == "ai" and game.current_turn == 'O':
        return await query.answer("Axiom is thinking...", show_alert=True)
    
    if not game.player2['id'] and game.mode == "friend":
        return await query.answer("Waiting for Player 2!", show_alert=True)
    
    current_player = game.get_current_player()
    if query.from_user.id != current_player['id']:
        return await query.answer(f"It's {current_player['name']}'s turn!", show_alert=True)
    
    if not game.is_valid_move(position):
        return await query.answer("Cell already filled!", show_alert=True)
    
    success, msg = game.make_move(position, current_player['symbol'])
    
    if success:
        await send_game_message(chat_id, game)
        await query.answer(f"✅ {msg}", show_alert=False)
        
        # AI move if needed
        if game.mode == "ai" and not game.game_over and game.current_turn == 'O':
            await make_ai_move(chat_id, game)

@app.on_callback_query(filters.regex("^(status_info|new_game|view_stats)$"))
async def other_callbacks(client: Client, query: CallbackQuery):
    """Handle other buttons"""
    chat_id = query.message.chat.id
    
    if chat_id not in active_games:
        return await query.answer("Game not found!", show_alert=True)
    
    game = active_games[chat_id]
    
    if query.data == "status_info":
        await query.answer("Just play your turn!", show_alert=False)
    
    elif query.data == "new_game":
        if query.from_user.id not in [game.player1['id'], game.player2['id']]:
            return await query.answer(" Not your game!", show_alert=True)
        
        # Reset game
        game.board = [''] * 9
        game.current_turn = 'X'
        game.winner = None
        game.game_over = False
        game.moves_count = 0
        
        await send_game_message(chat_id, game)
        await query.answer("🔄 New Game Started!", show_alert=False)
    
    elif query.data == "view_stats":
        p1_wins = game.player1['wins']
        p2_wins = game.player2['wins']
        
        stats_text = (
            f"📊 <b>Statistics</b>\n\n"
            f"{game.player1['name']}: {p1_wins} wins\n"
            f"⭕ {game.player2['name']}: {p2_wins} wins"
        )
        
        await query.answer(stats_text, show_alert=True)

@app.on_message(filters.command("mygame"))
async def my_game_command(client: Client, message: Message):
    user_id = message.from_user.id
    
    if user_id not in player_sessions:
        return await message.reply("❌ No active game!", parse_mode=ParseMode.MARKDOWN)
    
    chat_id = player_sessions[user_id]
    
    if chat_id not in active_games:
        del player_sessions[user_id]
        return await message.reply(" Game expired!", parse_mode=ParseMode.MARKDOWN)
    
    game = active_games[chat_id]
    caption = get_game_caption(game)
    
    await message.reply(caption, parse_mode=ParseMode.HTML)

@app.on_message(filters.command("stats"))
async def stats_command(client: Client, message: Message):
    user_id = message.from_user.id
    total_wins = 0
    total_games = 0
    
    for chat_id, game in active_games.items():
        if user_id in [game.player1['id'], game.player2['id']]:
            total_games += 1
            if game.player1['id'] == user_id:
                total_wins += game.player1['wins']
            else:
                total_wins += game.player2['wins']
    
    if total_games > 0:
        win_rate = (total_wins/total_games*100) if total_games > 0 else 0
        stats_text = (
            f"📊 <b>Your Statistics</b>\n\n"
            f" Active Games: {total_games}\n"
            f"🏆 Total Wins: {total_wins}\n"
            f"🎯 Win Rate: {win_rate:.1f}%"
        )
    else:
        stats_text = "📊 No games played yet!"
    
    await message.reply(stats_text, parse_mode=ParseMode.HTML)

@app.on_message(filters.command("help"))
async def help_command(client: Client, message: Message):
    await message.reply_text(
        "<b>Need Help?</b>\n\n"
        "<b>Quick Start:</b>\n"
        "1. /newttt - Create game\n"
        "2. Choose mode (Friend/AI)\n"
        "3. Tap buttons to play\n\n"
        "<b>Tips:</b>\n"
        "• X goes first\n"
        "• Get 3 in a row to win\n"
        "• Red = X, Green = O",
        parse_mode=ParseMode.HTML
    )

if __name__ == "__main__":
    logger.info(" Tic-Tac-Toe Bot V2 Started - Custom Colors + AI")
    app.run()
