"""Claude with tools, giving back plain text as it arrives so Rocky can start speaking early."""

MOST_STEPS = 6


def pieces(client, toolbox, messages, system, **request):
    """Yield bits of the answer. Returns how it ended: end_turn, refusal, max_tokens or too_long."""
    messages, system = list(messages), f"{system}\n\n{toolbox.rules()}"
    tools = toolbox.tools()
    if tools:
        request["tools"] = tools
    for _ in range(MOST_STEPS):
        with client.messages.stream(messages=messages, system=system, **request) as stream:
            said = False
            for bit in stream.text_stream:
                said = said or bool(bit.strip())
                yield bit
            message = stream.get_final_message()
        if message.stop_reason != "tool_use":
            return message.stop_reason
        if said:
            yield " "                       # so two sentences don't run together
        messages.append({"role": "assistant", "content": message.content})
        results = []
        for block in message.content:
            if block.type == "tool_use":
                answer, wrong = toolbox.run(block.name, block.input)
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": answer, **({"is_error": True} if wrong else {})})
        messages.append({"role": "user", "content": results})
    return "too_long"


def another_way(client, model, wish):
    """Look for how the person could get something done that Rocky can't. Gives (for now, how to build it)."""
    text = search(client, model, wish, 'A small home-made desk robot (Raspberry Pi 4, camera, microphone, speaker, small screen, Python) can\'t do what the message asks yet. '
                  "Search the web, then answer in exactly two lines of plain words, without links or symbols. "
                  "NOW: the easiest free way the person can get it done themselves today, in at most 30 words. "
                  "BUILD: the free service or library that would let the robot do it, in at most 40 words.")
    now, _, build = text.partition("BUILD:")
    return now.replace("NOW:", "").strip(), build.strip()


def search(client, model, question, rules="Search the web, then answer in at most 80 plain words with the key facts and dates. Say so if you can't find it."):
    """Look something up in a separate conversation that knows nothing about you. About one cent a search."""
    messages = [{"role": "user", "content": question}]
    for _ in range(3):
        message = client.messages.create(
            model=model, max_tokens=4000, messages=messages, output_config={"effort": "low"},
            system=rules,
            tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 2}])
        if message.stop_reason != "pause_turn":
            break
        messages.append({"role": "assistant", "content": message.content})
    return " ".join("".join(b.text for b in message.content if b.type == "text").split()) or "Nothing useful came up."
