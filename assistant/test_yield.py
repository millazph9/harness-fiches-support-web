def suivre():
    yield "Avant"
    print("Je fais le travail")
    yield "Après"

for message in suivre():
    print(message)