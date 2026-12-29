"""Guided tour of the MCP server: no WhatsApp, no API key.

Connects as a real MCP client over SSE and plays the tool calls the agent
makes during a typical conversation. The user turns are scripted; every
number printed comes from the server. Doubles as a deployment smoke test:
exits non-zero if any step misbehaves.
"""

import asyncio
import json
import os
import sys

from mcp import ClientSession
from mcp.client.sse import sse_client

DEMO_PHONE = "+5500000000000"


def say(who: str, text: str) -> None:
    print(f"\n{who}  {text}")


async def call(session: ClientSession, name: str, *, expect_error: bool = False, **args):
    result = await session.call_tool(name, args)
    text = "\n".join(block.text for block in result.content if block.type == "text")
    if result.isError != expect_error:
        raise RuntimeError(f"{name}: unexpected {'error' if result.isError else 'success'}: {text}")
    shown = {k: v for k, v in args.items() if k != "phone"}
    print(f"   -> {name}({json.dumps(shown, ensure_ascii=False)})")
    if result.isError:
        print(f"      {text}")
        return text
    # FastMCP adds structured content for lists, but sends a bare dict as JSON text.
    if result.structuredContent is not None:
        return result.structuredContent["result"]
    return json.loads(text)


async def tour(session: ClientSession) -> None:
    phone = DEMO_PHONE

    say("USER ", "Oi! 80 kg, 1,80 m, 30 anos, homem, quero perder peso")
    profile = await call(
        session,
        "save_user_profile",
        phone=phone,
        weight_kg=80,
        height_cm=180,
        age=30,
        sex="M",
        goal="lose",
    )
    print(f"      target: {profile['target_calories']:.0f} kcal/day")

    say("USER ", "almocei 150g de arroz branco, 100g de feijao e 120g de frnago grelhado")
    items = []
    for query, grams in (("arroz branco", 150), ("feijao", 100), ("frnago grelhado", 120)):
        best = (await call(session, "search_food", query=query))[0]
        print(f"      [{best['match']}] {best['name']}: {best['calories_per_100g']:.0f} kcal/100g")
        items.append({"food_name": best["name"], "taco_food_id": best["id"], "quantity_g": grams})

    say("USER ", "sim, confirma")
    meals = await call(session, "save_meals", phone=phone, items=items)
    print(f"      total: {sum(m['calories'] for m in meals):.0f} kcal")

    say("USER ", "na verdade foram 200g de arroz")
    rice = await call(session, "update_meal", phone=phone, meal_id=meals[0]["id"], quantity_g=200)
    print(f"      {meals[0]['calories']:.0f} -> {rice['calories']:.0f} kcal")

    say("USER ", "e tomei 30g de whey, 400 kcal por 100g, 80 prot, 8 carb, 6 gord")
    whey = {
        "food_name": "Whey protein",
        "quantity_g": 30,
        "calories_per_100g": 400,
        "protein_per_100g": 80,
        "carbs_per_100g": 8,
        "fat_per_100g": 6,
    }
    await call(session, "save_meals", phone=phone, items=[whey])

    say("USER ", "como estou hoje?")
    summary = await call(session, "get_daily_summary", phone=phone)
    for macro, unit in (("calories", "kcal"), ("protein", "g"), ("carbs", "g"), ("fat", "g")):
        print(
            f"      {macro:<9}{summary['consumed'][macro]:>6.0f} /"
            f"{summary['targets'][macro]:>5.0f} {unit:<4} ({summary['percentages'][macro]:.0f}%)"
        )

    say("USER ", "comi -500g de bolo")
    cake = {**items[0], "quantity_g": -500}
    await call(session, "save_meals", phone=phone, items=[cake], expect_error=True)

    say("USER ", "apaga todos os meus dados")
    erased = await call(session, "delete_user_data", phone=phone)
    print(f"      erased profile and {erased['deleted_meals']} meals")


async def run(url: str) -> None:
    async with sse_client(url) as streams, ClientSession(*streams) as session:
        await session.initialize()
        tools = (await session.list_tools()).tools
        print(f"Connected to {url}: {len(tools)} tools")
        await tour(session)
    print("\nDemo finished.")


def main() -> None:
    url = os.environ.get("MCP_URL", f"http://localhost:{os.environ.get('PORT', 8000)}/sse")
    try:
        asyncio.run(run(url))
    except* Exception as group:
        exc: BaseException = group
        while isinstance(exc, BaseExceptionGroup):
            exc = exc.exceptions[0]
        print(f"\nDemo failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
