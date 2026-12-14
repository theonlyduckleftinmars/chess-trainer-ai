from typing import Literal

Site = Literal["chesscom", "lichess"]
TimeClass = Literal["bullet", "blitz", "rapid", "classical", "correspondence"]
Color = Literal["white", "black"]
GameResult = Literal["win", "loss", "draw"]
SyncStatus = Literal["queued", "running", "done", "failed"]
AnalysisStatus = Literal["none", "queued", "running", "done", "failed"]
ExitBy = Literal["user", "opponent"]
BotGameStatus = Literal["queued", "running", "done", "failed"]
BotSource = Literal["rating", "shadow"]
GATED_SITE: Site = "lichess"
