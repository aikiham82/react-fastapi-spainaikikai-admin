"""Payments and what they give change one at a time: two at once would each decide on what the other is changing."""

import asyncio

one_change_at_a_time = asyncio.Lock()
