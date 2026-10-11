import duckdb

from app.agent.provider import LLMReply, ToolCall


def tool_reply(name: str, /, input_tokens: int = 0, output_tokens: int = 0, **args) -> LLMReply:
    return LLMReply(
        tool_call=ToolCall(id=f"call-{name}", name=name, args=args),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )


def text_reply(text: str) -> LLMReply:
    return LLMReply(text=text)


class FakeLLM:
    """Returns the scripted replies in order. `received` keeps the messages of each call."""

    def __init__(self, script: list[LLMReply]):
        self.script = list(script)
        self.received: list[list[dict]] = []

    @property
    def calls(self) -> int:
        return len(self.received)

    def generate(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        self.received.append(list(messages))  # copy: the loop keeps appending to its list
        if len(self.received) > len(self.script):
            raise AssertionError("FakeLLM script ran out: the loop called the LLM more often than scripted")
        return self.script[len(self.received) - 1]


def football_cursor():
    """A tiny in-memory database with the four tables the find_entity tool reads, for tests that need no real file."""
    db = duckdb.connect()
    db.execute("""
        CREATE TABLE players (player_id INTEGER, name VARCHAR, country_of_citizenship VARCHAR,
                              current_club_name VARCHAR, market_value_in_eur INTEGER);
        INSERT INTO players VALUES
          (1, 'Khvicha Kvaratskhelia', 'Georgia', 'Paris Saint-Germain', 80000000),
          (2, 'Diogo Costa', 'Portugal', 'FC Porto', 40000000),
          (3, 'Diogo Costa', 'Portugal', 'FC Famalicão', 250000),
          (4, 'Haris Hajradinović', 'Bosnia-Herzegovina', 'Kasimpasa', 1200000),
          (5, 'Jude Bellingham', 'England', 'Real Madrid', 130000000),
          (6, 'Jobe Bellingham', 'England', 'Borussia Dortmund', 40000000),
          (7, 'Cristiano Ronaldo', 'Portugal', 'Al-Nassr', 15000000),
          (8, 'Ronaldo', 'Brazil', 'Corinthians', 1000000),
          (9, 'Zed Same', 'Norway', 'Club A', 1000000),
          (10, 'Zed Same', 'Norway', 'Club B', 50000000),
          (11, 'Icelandic Jones', 'England', 'Club C', 1000);
        INSERT INTO players SELECT 100 + i, 'Ana Santos', 'Brazil', NULL, i * 1000 FROM range(8) t(i);
        CREATE TABLE clubs (club_id VARCHAR, name VARCHAR, domestic_competition_id VARCHAR);
        INSERT INTO clubs VALUES ('281', 'Manchester City', 'GB1'), ('2288', 'Swansea City', 'GB1'),
                                 ('418', 'Real Madrid', 'ES1'), ('900', 'Real Madrid Castilla', 'ES3'),
                                 ('300', 'Manchester United', 'GB1'), ('27', 'Bayern Munich', 'L1'),
                                 ('901', 'Madrid Reserves Castilla', 'ES3'),
                                 ('2282', 'Club Brugge KV', 'BE1'), ('2281', 'Cercle Brugge KSV', 'BE1'), ('0', '', 'ES9');
        CREATE TABLE competitions (competition_id VARCHAR, name VARCHAR, country_name VARCHAR, type VARCHAR);
        INSERT INTO competitions VALUES
          ('TR1', 'super-lig', 'Türkiye', 'domestic_league'),
          ('RU1', 'premier-liga', 'Russia', 'domestic_league'),
          ('UKR1', 'premier-liga', 'Ukraine', 'domestic_league'),
          ('GB1', 'premier-league', 'England', 'domestic_league'),
          ('ES1', 'laliga', 'Spain', 'domestic_league'),
          ('L1', 'bundesliga', 'Germany', 'domestic_league'),
          ('A1', 'bundesliga', 'Austria', 'domestic_league'),
          ('IT1', 'serie-a', 'Italy', 'domestic_league'),
          ('IT2', 'serie-b', 'Italy', 'domestic_league');
        CREATE TABLE national_teams (national_team_id VARCHAR, name VARCHAR, confederation VARCHAR);
        INSERT INTO national_teams VALUES ('3381', 'Türkiye', 'UEFA'), ('3574', 'Iceland', 'UEFA');
    """)
    return db.cursor()
