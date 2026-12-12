import pathlib
import custom_components  # the test plugin's package; add ours to its search path

custom_components.__path__.append(str(pathlib.Path(__file__).parents[1] / "custom_components"))
