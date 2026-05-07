# from openai import OpenAI

# client = OpenAI(
#   base_url = "https://integrate.api.nvidia.com/v1",
#   api_key = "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"
# )

# completion = client.chat.completions.create(
#   model="minimaxai/minimax-m2.7",
#   messages=[{"role":"user","content":"Which number is larger, 9.11 or 9.8?"}],
#   temperature=1,
#   top_p=0.7,
#   max_tokens=4096,
#   stream=True
# )

# for chunk in completion:
#   if not getattr(chunk, "choices", None):
#     continue
#   if chunk.choices[0].delta.content is not None:
#     print(chunk.choices[0].delta.content, end="")
  
import time
import re
from playwright.sync_api import sync_playwright, expect


import asyncio
from playwright.async_api import async_playwright

# async def main():
#     async with async_playwright() as p:
#         browser = await p.chromium.launch(headless=False)
#         page = await browser.new_page()
#         await page.goto("https://www.baidu.com")
#         print(await page.title())
#         await browser.close()

from openai import OpenAI

client = OpenAI(
  base_url="https://openrouter.ai/api/v1",
  api_key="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",
)

# First API call with reasoning
response = client.chat.completions.create(
  model="baidu/cobuddy:free",
  messages=[
          {
            "role": "user",
            "content": "How many r's are in the word 'strawberry'?"
          }
        ],
  extra_body={"reasoning": {"enabled": True}}
)

# Extract the assistant message with reasoning_details
response = response.choices[0].message

print("Assistant's response:", response.content)