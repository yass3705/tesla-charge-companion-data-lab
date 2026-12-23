import unittest
from xml.sax.saxutils import escape
from scripts import belib_pdf_cells as b

def page(rows):
    words=[]
    for y,x,text in rows:
        cur=x
        for word in text.split():
            width=max(4,len(word)*4)
            words.append(f'<word xMin="{cur}" xMax="{cur+width}" yMin="{y}" yMax="{y+5}">{escape(word)}</word>')
            cur+=width+3
    return '<html><body><doc><page>'+''.join(words)+'</page></doc></body></html>'

def charging(new=True):
    rows=[(10,20,"En vigueur à partir du "+("7 décembre 2026" if new else "2 juin 2025")),
          (37,15,"Visiteurs"),(142,15,"Abonnés non résidents"),(262,15,"Abonnés résidents"),
          (335,8,"Jour"),(395,8,"20h-23h"),(455,8,"23h-08h"),
          (520,10,"Un tarif de 10 € TTC / heure sera appliqué après 14 heures de connexion à une borne.")]
    starts=[100,250,400,550]
    for y in (50,170,290):
        for x,label in zip(starts,("MOTO","FLEX","BOOST","BOOST+")):rows.append((y,x,label))
    e="0,35" if new else "0,33";m="0,23" if new else "0,22";f="0,58" if new else "0,57"
    def rates(y,moto,flex,energy,boost,plus):
        rows.extend([(y,100,energy+" € TTC / kWh"),(y,250,energy+" € TTC / kWh"),
                     (y,400,boost+" € TTC / 15 min"),(y,550,plus+" € TTC / min")])
        if moto is not None:rows.extend([(y+12,100,moto+" € TTC / 15 min"),(y+12,250,flex+" € TTC / 15 min")])
    rates(78,m,f,e,"2,30","0,42")
    rates(198,"0,17","0,37",e,"2,00","0,38")
    rates(327,"0,17","0,37",e,"2,00","0,38")
    rates(391,None,None,e,"2,00","0,38")
    rates(452,None,None,"0,25","2,00","0,38")
    return page(rows)
def booking():
    rows=[(3,20,"Tarifs de réservation"),(10,20,"En vigueur à partir du 2 Juin 2025"),(110,10,"La réservation bloque l’accès à la borne pour 15 minutes et est facturée selon les tarifs ci-dessus.")]
    for x,label,amount in zip([100,250,400,550],["MOTO","FLEX","BOOST","BOOST+"],["0.17","0.37","2.00","5.70"]):
        rows.extend([(50,x,label),(80,x,amount+" € TTC"),(170,x,label),(200,x,amount+" EUR")])
    return page(rows)
class Cells(unittest.TestCase):
    def test_previous_and_current_tables(self):
        old=b.parse_charging(charging(False));new=b.parse_charging(charging(True))
        self.assertEqual((old["effectiveFrom"],new["effectiveFrom"]),("2025-06-02","2026-12-07"))
        self.assertEqual(old["rows"]["visitor"]["flex"],{"eurPerKwh":.33,"eurPer15MinConnected":.57})
        self.assertEqual(new["rows"]["visitor"]["flex"],{"eurPerKwh":.35,"eurPer15MinConnected":.58})
        self.assertEqual(new["rows"]["night2000To2300"]["moto"],{"eurPerKwh":.35,"connectedTimeComponentEur":0.0})
        self.assertEqual(new["rows"]["night2300To0800"]["flex"],{"eurPerKwh":.25,"connectedTimeComponentEur":0.0})
        self.assertEqual(new["longConnection"]["thresholdHours"],14)
        self.assertEqual(b.parse_booking(booking())["boostPlusEur"],5.7)
    def test_no_old_generic_value_bag(self):
        with self.assertRaises(ValueError):b.parse_charging(page([(10,10,"2025 0,33 0,57 2,30 0,42")]))
    def test_changed_boost_night_rejected_for_current_engine(self):
        x=charging(True).replace('>0,38</word>','>0,44</word>',1)
        # Replacing first occurrence may target nonresident; mutate exact last night instead.
        x=charging(True).rsplit('>0,38</word>',1);x='>0,44</word>'.join(x)
        with self.assertRaisesRegex(ValueError,"boost_night_difference"):b.parse_charging(x)
    def test_missing_unit_rejected(self):
        with self.assertRaises(ValueError):b.parse_charging(charging(True).replace('>0,58</word>','>none</word>',1))
if __name__=="__main__":unittest.main()
