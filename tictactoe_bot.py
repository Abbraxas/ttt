import os
import logging
import time
from typing import Dict, Optional, Tuple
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
player_sessions: Dict[int, int] = {}  # user_id -> chat_id

class TicTacToeGame:
    def __init__(self, chat_id: int, player1_id: int, player1_name: str, msg_id: Optional[int] = None):
        self.chat_id = chat_id
        self.msg_id = msg_id
        self.board = [''] * 9  # Empty cells
        self.player1 = {
            'id': player1_id,
            'name': player1_name,
            'symbol': 'X',
            'wins': 0
        }
        self.player2 = {
            'id': None,
            'name': None,
            'symbol': 'O',
            'wins': 0
        }
        self.current_turn = 'X'  # X always starts
        self.winner = None
        self.game_over = False
        self.moves_count = 0
        self.selected_cell = None  # For two-tap selection
        self.created_at = time.time()
    
    def is_valid_move(self, position: int) -> bool:
        """Check if move is valid"""
        return 0 <= position < 9 and self.board[position] == ''
    
    def make_move(self, position: int, symbol: str) -> Tuple[bool, str]:
        """Make a move and return (success, message)"""
        if not self.is_valid_move(position):
            return False, "Cell already filled!"
        
        self.board[position] = symbol
        self.moves_count += 1
        
        # Check for winner
        if self.check_winner(symbol):
            self.winner = symbol
            self.game_over = True
            winner_name = self.player1['name'] if symbol == 'X' else self.player2['name']
            if symbol == 'X':
                self.player1['wins'] += 1
            else:
                self.player2['wins'] += 1
            return True, f"{winner_name} WINS!"
        
        # Check for draw
        if self.moves_count == 9:
            self.game_over = True
            # IMPORTANT: Switch turn even on draw for fair play
            self.current_turn = 'O' if symbol == 'X' else 'X'
            return True, "Game Draw!"
        
        # Switch turn
        self.current_turn = 'O' if symbol == 'X' else 'X'
        self.selected_cell = None
        return True, "Move successful!"
    
    def check_winner(self, symbol: str) -> bool:
        """Check if the given symbol has won"""
        winning_combinations = [
            [0, 1, 2], [3, 4, 5], [6, 7, 8],  # Rows
            [0, 3, 6], [1, 4, 7], [2, 5, 8],  # Columns
            [0, 4, 8], [2, 4, 6]  # Diagonals
        ]
        return any(all(self.board[pos] == symbol for pos in combo) for combo in winning_combinations)
    
    def get_current_player(self) -> dict:
        """Get the current player's data"""
        return self.player1 if self.current_turn == 'X' else self.player2
    
    def get_opponent(self, user_id: int) -> Optional[dict]:
        """Get opponent player data"""
        if user_id == self.player1['id']:
            return self.player2
        elif user_id == self.player2['id']:
            return self.player1
        return None

def create_game_keyboard(game: TicTacToeGame) -> InlineKeyboardMarkup:
    """Create 3x3 grid keyboard with ALL GREEN buttons"""
    keyboard = []
    
    for row in range(3):
        buttons_row = []
        for col in range(3):
            position = row * 3 + col
            cell_value = game.board[position]
            
            # Determine button text
            if cell_value == 'X':
                button_text = "❌"
            elif cell_value == 'O':
                button_text = "⭕"
            else:
                button_text = " "  # Empty cell dot
            
            # ALL buttons GREEN by default
            button_style = ButtonStyle.SUCCESS
            
            button = InlineKeyboardButton(
                text=button_text,
                callback_data=f"cell_{position}",
                style=button_style
            )
            buttons_row.append(button)
        
        keyboard.append(buttons_row)
    
    # Add status row
    if game.game_over:
        if game.winner:
            winner_name = game.player1['name'] if game.winner == 'X' else game.player2['name']
            status_text = f"{winner_name} Wins!"
        else:
            status_text = "Game Draw!"
    else:
        current_player = game.get_current_player()
        if current_player['name']:
            symbol_emoji = "❌" if current_player['symbol'] == 'X' else ""
            status_text = f"{current_player['name']}'s Turn {symbol_emoji}"
        else:
            status_text = "Waiting for Player 2 to join..."
    
    keyboard.append([InlineKeyboardButton(status_text, callback_data="status_info", style=ButtonStyle.DANGER)])
    
    # Add control buttons - FIXED: Show even when game is over
    if game.player2['id']:
        keyboard.append([
            InlineKeyboardButton("🔄 New Game", callback_data="new_game", style=ButtonStyle.PRIMARY),
            InlineKeyboardButton("📊 Stats", callback_data="view_stats", style=ButtonStyle.PRIMARY)
        ])
    
    return InlineKeyboardMarkup(keyboard)

def get_game_caption(game: TicTacToeGame) -> str:
    """Generate rich caption with player mentions using HTML tags"""
    # Create mentions
    player1_mention = f"<a href='tg://user?id={game.player1['id']}'>{game.player1['name']}</a>"
    
    if game.player2['name']:
        player2_mention = f"<a href='tg://user?id={game.player2['id']}'>{game.player2['name']}</a>"
    else:
        player2_mention = "Waiting..."
    
    # Build caption with HTML bold tags
    caption = (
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
            caption += f"Tap /join to join the as second player.\n⏳ <b>{current_player['name']}'s Turn</b>\n"
            caption += "Tap a green button to select & play!"
        else:
            caption += "<b>Type /join to play!</b>"
    
    return caption

async def send_game_message(chat_id: int, game: TicTacToeGame, text: str = None):
    """Send or update game message"""
    caption = get_game_caption(game)
    keyboard = create_game_keyboard(game)
    
    try:
        if game.msg_id:
            # Try to edit existing message
            await app.edit_message_text(
                chat_id=chat_id,
                message_id=game.msg_id,
                text=caption,
                reply_markup=keyboard,
                parse_mode=ParseMode.HTML
            )
        else:
            # Send new message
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
        # If edit fails, send new message
        msg = await app.send_message(
            chat_id=chat_id,
            text=caption,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )
        game.msg_id = msg.id
        return msg

@app.on_message(filters.command("start"))
async def start_command(client: Client, message: Message):
    """Handle /start command"""
    help_text = (
        "<b>Tic-Tac-Toe Bot</b>\n\n"
        "<b>Welcome to the ultimate Tic-Tac-Toe experience!</b>\n\n"
        "<b>Commands:</b>\n"
        "/newttt - Create a new game\n"
        "/join - Join an existing game\n"
        "/mygame - Check your active game\n"
        "/stats - View your statistics\n"
        "/help - Show this help message\n\n"
        "<b>How to Play:</b>\n"
        "1. Create game with /newttt\n"
        "2. Your friend joins with /join\n"
        "3. Tap any GREEN button to select\n"
        "4. Tap again to place your mark\n"
        "5. Get 3 in a row to win!\n\n"
        "<b>Features:</b>\n"
        "• Multiple games in one group\n"
        "• Player mentions & stats\n"
        "• Beautiful green buttons\n"
        "• Turn-based gameplay"
    )
    await message.reply_text(help_text, parse_mode=ParseMode.HTML)

@app.on_message(filters.command("newttt"))
async def new_game_command(client: Client, message: Message):
    """Create new Tic-Tac-Toe game"""
    chat_id = message.chat.id
    
    # Check if user already has a game
    if chat_id in active_games:
        existing_game = active_games[chat_id]
        if existing_game.player1['id'] == message.from_user.id or \
           (existing_game.player2['id'] and existing_game.player2['id'] == message.from_user.id):
            return await message.reply(
                "⛔ You already have an active game!\n"
                "Finish it or use /newgame to restart.",
                parse_mode=ParseMode.MARKDOWN
            )
    
    # Create new game
    player1_name = message.from_user.first_name
    game = TicTacToeGame(chat_id, message.from_user.id, player1_name)
    active_games[chat_id] = game
    player_sessions[message.from_user.id] = chat_id
    
    # Send game board
    await send_game_message(chat_id, game)
    
    # Delete command message
    try:
        await message.delete()
    except:
        pass

@app.on_message(filters.command("join"))
async def join_game_command(client: Client, message: Message):
    """Join existing game as Player 2"""
    chat_id = message.chat.id
    
    if chat_id not in active_games:
        return await message.reply(
            "No active game found!\n"
            "Use /newttt to create a game.",
            parse_mode=ParseMode.MARKDOWN
        )
    
    game = active_games[chat_id]
    
    # Check if already joined
    if game.player2['id']:
        return await message.reply(
            "⛔ Game already full!\n"
            "Wait for it to finish or create a new game.",
            parse_mode=ParseMode.MARKDOWN
        )
    
    # Check if trying to join own game
    if message.from_user.id == game.player1['id']:
        return await message.reply(
            "⛔ You created this game!\n"
            "Wait for someone else to join.",
            parse_mode=ParseMode.MARKDOWN
        )
    
    # Join the game
    game.player2['id'] = message.from_user.id
    game.player2['name'] = message.from_user.first_name
    player_sessions[message.from_user.id] = chat_id
    
    await message.reply(
        f"✅ <b>{message.from_user.first_name} joined as Player 2!</b>\n\n"
        f"🎮 <b>Game Started!</b>\n"
        f"❌ {game.player1['name']} goes first!",
        parse_mode=ParseMode.HTML
    )
    
    # Update game board
    await send_game_message(chat_id, game)

@app.on_callback_query(filters.regex(r"^cell_(\d+)$"))
async def cell_callback(client: Client, query: CallbackQuery):
    """Handle cell selection and moves"""
    chat_id = query.message.chat.id
    
    if chat_id not in active_games:
        return await query.answer("Game not found!", show_alert=True)
    
    game = active_games[chat_id]
    position = int(query.data.split("_")[1])
    
    # Check if game is over
    if game.game_over:
        return await query.answer("Game is over!", show_alert=True)
    
    # Check if player 2 has joined
    if not game.player2['id']:
        return await query.answer(
            "Waiting for Player 2 to join!\n"
            "Tell them to use /join",
            show_alert=True
        )
    
    # Check if it's user's turn
    current_player = game.get_current_player()
    if query.from_user.id != current_player['id']:
        return await query.answer(
            f"It's {current_player['name']}'s turn!",
            show_alert=True
        )
    
    # Check if cell is valid
    if not game.is_valid_move(position):
        return await query.answer("Cell already filled!", show_alert=True)
    
    # Make the move
    success, msg = game.make_move(position, current_player['symbol'])
    
    if success:
        # Update game board
        await send_game_message(chat_id, game)
        await query.answer(f"✅ {msg}", show_alert=False)
    else:
        await query.answer(msg, show_alert=True)

@app.on_callback_query(filters.regex("^(status_info|new_game|view_stats)$"))
async def other_callbacks(client: Client, query: CallbackQuery):
    """Handle other callback buttons"""
    chat_id = query.message.chat.id
    
    if chat_id not in active_games:
        return await query.answer("Game not found!", show_alert=True)
    
    game = active_games[chat_id]
    
    if query.data == "status_info":
        await query.answer("Just play your turn!", show_alert=False)
    
    elif query.data == "new_game":
        # Check if user is player
        if query.from_user.id not in [game.player1['id'], game.player2['id']]:
            return await query.answer(" Not your game!", show_alert=True)
        
        # Reset game - FIXED: Don't swap players, just reset
        game.board = [''] * 9
        game.current_turn = 'X'  # X always starts fresh game
        game.winner = None
        game.game_over = False
        game.moves_count = 0
        game.selected_cell = None
        # Players remain the same - NO SWAP for fair play
        
        await send_game_message(chat_id, game)
        await query.answer("🔄 New Game Started!", show_alert=False)
    
    elif query.data == "view_stats":
        p1_wins = game.player1['wins']
        p2_wins = game.player2['wins']
        
        stats_text = (
            f"📊 <b>Game Statistics</b>\n\n"
            f"{game.player1['name']}: {p1_wins} wins\n"
            f"⭕ {game.player2['name']}: {p2_wins} wins\n\n"
            f"🎮 Current game: {'Over' if game.game_over else 'Active'}"
        )
        
        await query.answer(stats_text, show_alert=True)

@app.on_message(filters.command("mygame"))
async def my_game_command(client: Client, message: Message):
    """Show user's active game"""
    user_id = message.from_user.id
    
    if user_id not in player_sessions:
        return await message.reply(
            "❌ No active game found!\n"
            "Use /newttt to start a game.",
            parse_mode=ParseMode.MARKDOWN
        )
    
    chat_id = player_sessions[user_id]
    
    if chat_id not in active_games:
        del player_sessions[user_id]
        return await message.reply(
            "❌ Game session expired!\n"
            "Start a new game with /newttt.",
            parse_mode=ParseMode.MARKDOWN
        )
    
    game = active_games[chat_id]
    caption = get_game_caption(game)
    
    await message.reply(caption, parse_mode=ParseMode.HTML)

@app.on_message(filters.command("stats"))
async def stats_command(client: Client, message: Message):
    """Show user's overall statistics"""
    user_id = message.from_user.id
    total_wins = 0
    total_games = 0
    
    # Count from active games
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
            f"🎮 Active Games: {total_games}\n"
            f" Total Wins: {total_wins}\n"
            f"🎯 Win Rate: {win_rate:.1f}%\n\n"
            f"<b>Keep playing to improve!</b>"
        )
    else:
        stats_text = "📊 No games played yet!\n\nStart with /newttt"
    
    await message.reply(stats_text, parse_mode=ParseMode.HTML)

@app.on_message(filters.command("help"))
async def help_command(client: Client, message: Message):
    """Show help message"""
    await message.reply_text(
        "<b>Need Help?</b>\n\n"
        "<b>Quick Start:</b>\n"
        "1. /newttt - Create game\n"
        "2. /join - Join game\n"
        "3. Tap green buttons to play\n\n"
        "<b>Tips:</b>\n"
        "• X always goes first\n"
        "• Get 3 in a row to win\n"
        "• Block your opponent!\n\n"
        "Use /start for full help.",
        parse_mode=ParseMode.HTML
    )

if __name__ == "__main__":
    logger.info("⭕ Tic-Tac-Toe Bot Started - Full Featured & Fixed")
    app.run()
