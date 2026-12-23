from librecharts.core.sheetwindow import MIN_SHEET, tile


def test_the_sheet_lies_below_the_presentation() -> None:
    assert tile((100, 50, 1600, 1000)) == ((100, 50, 1600, 580), (100, 630, 1600, 420))


def test_the_sheet_gets_room_for_some_rows() -> None:
    found = tile((0, 0, 800, 780))
    assert found is not None
    assert found == ((0, 0, 800, 440), (0, 440, 800, MIN_SHEET))


def test_a_small_window_is_left_as_it_is() -> None:
    assert tile((0, 0, 800, 690)) is None


def test_the_title_bar_of_the_sheet_does_not_cover_the_presentation() -> None:
    found = tile((0, 0, 1600, 1000), title_bar=40)
    assert found is not None
    assert found[1] == (0, 620, 1600, 380)
