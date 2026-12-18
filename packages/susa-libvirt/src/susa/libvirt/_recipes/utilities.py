import random
import string


def random_name() -> str:
    length = 10

    characters = random.choices(string.ascii_letters + string.digits, k=length)
    return f"susa-{''.join(characters)}"
