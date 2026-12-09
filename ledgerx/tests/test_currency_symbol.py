from ledgerx.currency_symbol import clean_symbol


def test_egyptian_pound_alternatives_become_one_arabic_symbol():
	assert clean_symbol("EGP", "£ or ج.م") == "ج.م"
	assert clean_symbol("EGP", "ج.م or £") == "ج.م"


def test_a_symbol_the_owner_chose_is_never_touched():
	assert clean_symbol("EGP", "E£") is None
	assert clean_symbol("EGP", "ج.م") is None
	assert clean_symbol("USD", "$") is None


def test_other_currencies_with_or_are_left_alone():
	assert clean_symbol("SAR", "ر.س or SR") is None
