from wordtally import count_words, most_frequent


def test_counts_words_without_case():
    assert count_words("Tea, tea and coffee") == {"tea": 2, "and": 1, "coffee": 1}


def test_numbers_are_not_words():
    assert count_words("Order 66: 2 teapots") == {"order": 1, "teapots": 1}


def test_same_count_is_in_alphabetical_order():
    assert most_frequent("b a c c", 2) == [("c", 2), ("a", 1)]
