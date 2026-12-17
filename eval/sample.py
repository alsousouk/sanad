from reportlab.pdfgen import canvas
pages=[["Mitarbeiterhandbuch der erfundenen Beispiel GmbH","Jede Person hat 30 Urlaubstage pro Kalenderjahr.","Nicht genommener Urlaub verfaellt am 31. Maerz des Folgejahres."],
["Mobiles Arbeiten ist an bis zu drei Tagen pro Woche erlaubt.","Dienstags treffen sich alle Teams im Buero."],
["Das Weiterbildungsbudget betraegt 1500 Euro pro Jahr.","Krankmeldungen gehen bis 9 Uhr an die Teamleitung."]]
c=canvas.Canvas("static/sample.pdf")
for p in pages:
    for i,l in enumerate(p): c.drawString(60,780-i*22,l)
    c.showPage()
c.save()
