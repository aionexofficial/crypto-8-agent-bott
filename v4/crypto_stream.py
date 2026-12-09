import asyncio,json,time
from collections import deque
from cryptofeed import FeedHandler
from cryptofeed.exchanges import Bitget
from cryptofeed.defines import TRADES,TICKER,L2_BOOK
events=deque(maxlen=2000)
async def trade(event,receipt_timestamp):
    events.append({"kind":"trade","symbol":event.symbol,"price":float(event.price),"amount":float(event.amount),"side":event.side,"ts":event.timestamp})
async def ticker(event,receipt_timestamp):
    events.append({"kind":"ticker","symbol":event.symbol,"bid":float(event.bid),"ask":float(event.ask),"ts":receipt_timestamp})
async def book(event,receipt_timestamp):
    events.append({"kind":"book_update","symbol":event.symbol,"ts":receipt_timestamp})
def run(symbols):
    handler=FeedHandler()
    handler.add_feed(Bitget(symbols=symbols,channels=[TRADES,TICKER,L2_BOOK],callbacks={TRADES:trade,TICKER:ticker,L2_BOOK:book}))
    handler.run()
