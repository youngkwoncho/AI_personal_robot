"""Turns a question and the newest patrol photos into one spoken answer."""

import re

from personal_robot_vision.photos import age

NO_PHOTOS = '사진이 아직 없어요. 먼저 순찰을 시켜 주세요.'
NOT_SEEN = '사진에서는 안 보여요.'
CHECK_YOURSELF = '중요한 일이니 직접 확인해 주세요.'

# A wrong answer about one of these could hurt somebody.
DANGEROUS = ('가스', '불꽃', '인덕션', '레인지', '다리미', '난로', '히터',
             '장판', '잠겨', '잠겼', '잠가', '잠갔', '콘센트', '연기')

# Ways to end a request. In long lists the model makes things up.
YES_OR_NO = '"네" 또는 "아니요"로 시작해서 답한다.'
THREE_THINGS = '가장 크고 뚜렷하게 보이는 것 세 가지만 말한다.'
SHORT = '짧게 답한다.'


def answer(eyes, question, photos, now, asked=()):
    """
    Answer a question with the photos of the asked places, or with all.

    eyes.ask(file, request) asks the model about one photo.
    """
    if asked:
        photos = [photo for photo in photos if photo.place in asked]
    if not photos:
        return ' '.join([', '.join(asked), NO_PHOTOS]).strip()
    if asked or ending(about_one_photo(question)) != YES_OR_NO:
        text = ' '.join(describe(eyes, question, photo, now)
                        for photo in photos)
    else:
        text = search(eyes, question, photos, now)
    if any(word in question for word in DANGEROUS):
        text += ' ' + CHECK_YOURSELF
    return text


def describe(eyes, question, photo, now):
    """Answer a question about one place."""
    text = eyes.ask(photo.file, request(about_here(question, photo.place)))
    return f'{age(now - photo.time)} {photo.place} 사진이에요. {text}'


def request(question):
    """Write down what the model has to do."""
    return f'질문: {question}? {ending(question)}'


def ending(question):
    """Say what kind of answer a question needs."""
    if re.search('뭐|뭘|무엇', question):
        return THREE_THINGS
    if re.search('몇|무슨|누구|어때|어디', question):
        return SHORT
    return YES_OR_NO


def about_here(question, place):
    """
    Turn "is there a cat in the other room" into "is there a cat in this photo".

    Names of places mislead the model. It takes "the other room" for a room
    that is not in the photo, and "the sofa" for the seat of the sofa only.
    """
    name = r'\s*'.join(re.escape(letter) for letter in place if letter != ' ')
    return re.sub(name + r'(?!\S*\s*어디)', '이 사진', question)


def about_one_photo(question):
    """
    Turn "where is the cup" into "is there a cup".

    The model sees one photo at a time, and cannot say where something is that
    is not in it.
    """
    text = re.sub(r'어디\S*|있는지|혹시|봤\S*', ' ', question)
    text = ' '.join(re.sub(r'없\S*', '있어', text).split())
    complete = re.search(
        r'(있|켜|켰|꺼|껐|열려|열렸|닫|됐|되|보여|보이)\S*$', text)
    return text if complete else f'{text} 있어'


def search(eyes, question, photos, now):
    """Say in which places the thing from the question can be seen."""
    seen = []
    for photo in photos:
        text = eyes.ask(photo.file, request(
            f'이 사진에 {about_one_photo(question)}'), longest=4)
        if text.startswith(('네', '예')):
            seen.append(f'{age(now - photo.time)} {photo.place}')
    oldest = age(now - min(photo.time for photo in photos))
    if not seen:
        places = ', '.join(photo.place for photo in photos)
        return (f'{NOT_SEEN} {places} 사진을 봤고, '
                f'가장 오래된 것은 {oldest}에 찍었어요.')
    return f'{", ".join(seen)} 사진에 보여요.'
