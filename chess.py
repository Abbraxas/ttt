#!/usr/bin/env python3
"""
Axiom Chess Bot - Pyrogram + ButtonStyle + python-chess
8x8 Grid, Green/Blue Theme, Select & Move Mechanic
"""

import os
import logging
import chess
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

app = Client("chess_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

# Game Storage: chat_id -> { 'board': chess.Board, 'selected': square }
games = {}

# Unicode Chess Pieces
PIECES = {
    'P': '♙', 'N': '♘', 'B': '♗', 'R': '♖', 'Q': '♕', 'K': '♔',
    'p': '♟', 'n': '♞', 'b': '♝', 'r': '♜', 'q': '♛', 'k': '♚'
}

def get_piece_symbol(piece):
    if piece is None: return ' '
    return PIECES.get(piece.symbol(), ' ')

def create_chess_keyboard(board: chess.Board, selected_square: int = None) -> InlineKeyboardMarkup:
    """Generates 8x8 keyboard with ButtonStyles"""
    keyboard = []
    
    # Chess board is 8x8. We iterate from rank 8 down to rank 1.
    for rank in range(8, 0, -1):
        row_buttons = []
        for file in range(1, 9):
            square = chess.square(file - 1, rank - 1)
            piece = board.piece_at(square)
            symbol = get_piece_symbol(piece)
            
            # Determine Button Style (Checkerboard pattern)
            # If (rank + file) is even -> Light square (Green)
            # If (rank + file) is odd -> Dark square (Blue/Primary)
            is_light = (rank + file) % 2 == 0
            
            # Highlight selected square
            if square == selected_square:
                style = ButtonStyle.DANGER # Red highlight for selection
            elif is_light:
                style = ButtonStyle.SUCCESS # Green
            else:
                style = ButtonStyle.PRIMARY # Blue
            
            # Callback data: 'sq_e4' format
            sq_name = chess.square_name(square)
            btn = InlineKeyboardButton(
                text=f"{symbol}", 
                callback_data=f"sq_{sq_name}", 
                style=style
            )
            row_buttons.append(btn)
        
        keyboard.append(row_buttons)
    
    # Add Status/Controls row at the bottom
    status_text = "White's Turn" if board.turn == chess.WHITE else "Black's Turn"
    if board.is_checkmate():
        status_text = f"Checkmate! {'Black' if board.turn == chess.WHITE else 'White'} wins!"
    elif board.is_stalemate():
        status_text = "Stalemate! Draw."
    elif board.is_check():
        status_text += " (CHECK!)"
    
    keyboard.append([InlineKeyboardButton(f"♟ {status_text}", callback_data="status")])
    keyboard.append([InlineKeyboardButton("🔄 New Game", callback_data="new_game", style=ButtonStyle.DANGER)])
    
    return InlineKeyboardMarkup(keyboard)

@app.on_message(filters.command("start"))
async def start_cmd(client: Client, message: Message):
    text = (
        "♟ **Axiom Chess Bot**\n\n"
        "Play chess right here in Telegram!\n\n"
        "**How to play:**\n"
        "1. Tap a piece to select it (turns Red)\n"
        "2. Tap a valid square to move\n"
        "3. Invalid moves will be rejected\n\n"
        "**Commands:**\n"
        "/new - Start a new game"
    )
    await message.reply_text(text, parse_mode=ParseMode.MARKDOWN)

@app.on_message(filters.command("new"))
async def new_game_cmd(client: Client, message: Message):
    chat_id = message.chat.id
    # Initialize new board
    board = chess.Board()
    games[chat_id] = {
        'board': board,
        'selected': None
    }
    
    keyboard = create_chess_keyboard(board)
    await message.reply_photo(
        # You can generate an image here if you want, but for now let's just send text + buttons
        # Actually, let's send a clean text message with the board representation
        photo="https://upload.wikimedia.org/wikipedia/commons/thumb/d/d5/Chess_Board.svg/800px-Chess_Board.svg.png", # Generic chess board image
        caption="♟ **New Chess Game Started!**\nWhite to move.",
        reply_markup=keyboard,
        parse_mode=ParseMode.MARKDOWN
    )

@app.on_callback_query(filters.regex(r"^sq_([a-h][1-8])$"))
async def square_click(client: Client, query: CallbackQuery):
    chat_id = query.message.chat.id
    if chat_id not in games:
        return await query.answer("Start a new game with /new first!", show_alert=True)
    
    game_data = games[chat_id]
    board: chess.Board = game_data['board']
    selected = game_data['selected']
    target_sq_name = query.data.split("_")[1]
    target_sq = chess.parse_square(target_sq_name)
    
    # CASE 1: No piece selected yet
    if selected is None:
        piece = board.piece_at(target_sq)
        # Can only select own piece
        if piece and piece.color == board.turn:
            game_data['selected'] = target_sq
            # Update message to show selection (Red button)
            keyboard = create_chess_keyboard(board, selected_square=target_sq)
            await query.message.edit_reply_markup(reply_markup=keyboard)
            await query.answer(f"Selected {target_sq_name.upper()}")
        else:
            await query.answer("Select your own piece!", show_alert=True)
            
    # CASE 2: Piece already selected
    else:
        # If tapping the same square, deselect
        if selected == target_sq:
            game_data['selected'] = None
            keyboard = create_chess_keyboard(board)
            await query.message.edit_reply_markup(reply_markup=keyboard)
            await query.answer("Deselected")
            return
            
        # Try to make the move
        move = chess.Move(selected, target_sq)
        
        # Check for promotion (auto-queen for simplicity)
        if move.promotion is None and board.piece_at(selected).piece_type == chess.PAWN:
            if target_sq >= 56 or target_sq <= 7: # Rank 1 or 8
                move.promotion = chess.QUEEN
        
        if move in board.legal_moves:
            board.push(move)
            game_data['selected'] = None # Reset selection
            
            # Check game end
            caption = "♟ **Move Made!**\n"
            if board.is_checkmate():
                winner = "Black" if board.turn == chess.WHITE else "White"
                caption += f"🏆 **Checkmate! {winner} wins!**"
            elif board.is_stalemate():
                caption += " **Stalemate! Draw.**"
            elif board.is_check():
                caption += "️ **Check!**"
            else:
                turn = "White" if board.turn == chess.WHITE else "Black"
                caption += f"➡️ **{turn}'s turn**"
                
            await query.message.edit_caption(caption=caption, parse_mode=ParseMode.MARKDOWN)
            keyboard = create_chess_keyboard(board)
            await query.message.edit_reply_markup(reply_markup=keyboard)
            await query.answer("Move successful!")
        else:
            # Invalid move - maybe select the new piece if it's theirs
            piece = board.piece_at(target_sq)
            if piece and piece.color == board.turn:
                game_data['selected'] = target_sq
                keyboard = create_chess_keyboard(board, selected_square=target_sq)
                await query.message.edit_reply_markup(reply_markup=keyboard)
                await query.answer(f"Invalid move. Selected {target_sq_name.upper()}")
            else:
                await query.answer("Invalid move!", show_alert=True)

@app.on_callback_query(filters.regex("^new_game$"))
async def restart_game(client: Client, query: CallbackQuery):
    chat_id = query.message.chat.id
    board = chess.Board()
    games[chat_id] = {'board': board, 'selected': None}
    
    keyboard = create_chess_keyboard(board)
    await query.message.edit_caption(caption="♟ **New Game Started!**\nWhite to move.", parse_mode=ParseMode.MARKDOWN)
    await query.message.edit_reply_markup(reply_markup=keyboard)
    await query.answer("Game restarted!")

@app.on_callback_query(filters.regex("^status$"))
async def status_query(client: Client, query: CallbackQuery):
    await query.answer("Just watching the board!", show_alert=False)

if __name__ == "__main__":
    logger.info("♟ Chess Bot Started")
    app.run()
