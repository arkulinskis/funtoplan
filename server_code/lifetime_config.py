"""What the one-time unlock means in Fun To Plan (Lifetime.py is the same in every app; this file is the app's own).

One person pays, the whole family board has it (home_api.family_unlocked). Everything that was free stays free for everybody;
privacy, two homes, the sitter link and deleting are never locked. The locks are checked on the server:
home_api.m_tablet_link (connecting a kitchen tablet) and home_api.m_gift_link (a gift list relatives can open).
"""
APP_NAME = "Fun To Plan"
FREE = [
    "The board, brownie points, chat, kid seats, the week and the phone calendar",
    "School letters, the door list, the small child view, the Sunday meeting",
    "Two homes, the sitter link and Child privacy",
    "Birthday guest list and gift ideas",
]
PAID = [
    "Kitchen tablet: up to three old tablets that always show today, dinner and the weather",
    "Gift lists: a link where relatives choose a present and nobody sees who gives what",
    "For the whole family board, for good. One person pays",
]
PRICE = 19
CAPS = {}
FREE_CAPS = {}
