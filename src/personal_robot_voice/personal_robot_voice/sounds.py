"""
Compares Korean words by how they sound.

The speech recognizer writes what it hears: "부엌으로" comes out as "부어크로"
and "로봇아" as "로보사". Both are right, so words are compared after applying
the same pronunciation rules to them.

A sound string has one letter per consonant or vowel.
"""

INITIALS = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ'
VOWELS = 'ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ'
FINALS = ['', *'ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ']

# Two consonants under a syllable: what stays, and what moves to a vowel.
DOUBLE = {'ㄳ': 'ㄱㅅ', 'ㄵ': 'ㄴㅈ', 'ㄶ': 'ㄴㅎ', 'ㄺ': 'ㄹㄱ', 'ㄻ': 'ㄹㅁ',
          'ㄼ': 'ㄹㅂ', 'ㄽ': 'ㄹㅅ', 'ㄾ': 'ㄹㅌ', 'ㄿ': 'ㄹㅍ', 'ㅀ': 'ㄹㅎ',
          'ㅄ': 'ㅂㅅ'}
# How a consonant sounds at the end of a syllable.
AT_END = {**dict.fromkeys('ㄲㅋ', 'ㄱ'), **dict.fromkeys('ㅅㅆㅈㅊㅌㅎ', 'ㄷ'),
          'ㅍ': 'ㅂ'}
# Vowels that are hard to tell apart.
SAME = str.maketrans('ㅔㅖㅒㅙㅞㅝ', 'ㅐㅐㅐㅚㅚㅓ')


def split(syllable):
    """Return the initial, vowel and final letter of a syllable."""
    code = ord(syllable) - ord('가')
    return (INITIALS[code // 588], VOWELS[code % 588 // 28],
            FINALS[code % 28])


def sounds(text):
    """Return how a text sounds. Everything but Korean is left out."""
    syllables = [split(c) for c in text if '가' <= c <= '힣']
    result = ''
    moved = ''  # Consonant that moves over from the previous syllable
    for number, (initial, vowel, final) in enumerate(syllables):
        if initial == 'ㅇ':
            initial = moved
        before_vowel = (number + 1 < len(syllables)
                        and syllables[number + 1][0] == 'ㅇ')
        stays, moved = final, ''
        if before_vowel and final != 'ㅇ':
            stays, moved = ('', final)
            if final in DOUBLE:
                stays, moved = DOUBLE[final]
            moved = moved.replace('ㅎ', '')
        elif final in DOUBLE:
            stays = DOUBLE[final][0]
        result += initial + vowel + AT_END.get(stays, stays)
    return result.translate(SAME)


def find(word, text):
    """
    Find the part of a text that sounds most like a word.

    Both are sound strings. Returns (difference, start, end), where the
    difference is the share of wrong letters, from 0 to 1.
    """
    # Edit distance in which the word may begin and end anywhere in the text.
    row = [(0, start) for start in range(len(text) + 1)]
    for number, letter in enumerate(word, start=1):
        previous, row = row, [(number, 0)]
        for position, heard in enumerate(text, start=1):
            errors, start = previous[position - 1]
            row.append(min(
                (errors + (letter != heard), start),
                (previous[position][0] + 1, previous[position][1]),
                (row[-1][0] + 1, row[-1][1])))
    errors, end = min((errors, end) for end, (errors, _) in enumerate(row))
    return errors / max(len(word), 1), row[end][1], end


def ends_open(word):
    """Return whether the last syllable has no final consonant."""
    return '가' <= word[-1:] <= '힣' and not split(word[-1])[2]


def towards(word):
    """Add 로 or 으로, as in 거실로 and 부엌으로."""
    smooth = ends_open(word) or split_final(word) == 'ㄹ'
    return word + ('로' if smooth else '으로')


def split_final(word):
    """Return the final consonant of the last syllable, or nothing."""
    return split(word[-1])[2] if '가' <= word[-1:] <= '힣' else ''


def calling(name):
    """Add 야 or 아, the way a friend is called: 초코야, 로봇아."""
    return name + ('야' if ends_open(name) else '아')
