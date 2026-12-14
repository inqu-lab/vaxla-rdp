# Växla RDP för Ubuntu med Xfce

Ett fristående tillägg för datorn du vill fjärrstyra. Målplattformen är Ubuntu 24.04 LTS med Xfce, Xorg och en inloggningshanterare som visar X11-sessioner, exempelvis LightDM. Du behöver varken Växla 1.0, TigerVNC, SSH-tunnel eller någon betaltjänst. På den andra datorn kan du använda en vanlig RDP-klient, exempelvis Windows Anslutning till fjärrskrivbord eller Remmina.

## Så fungerar det

Både den fysiska skärmen och fjärrklienten ansluter till samma Xorg-session hos xRDP. Lokalt startar FreeRDP i helskärm mot 127.0.0.1. Du loggar först in på Ubuntu och sedan i xRDP. Tillägget sparar inget lösenord. När xorgxrdp tar emot en ny anslutning till samma session kopplar drivrutinen bort den förra. FreeRDP avslutas då och inloggningshanteraren ska ta över den lokala skärmen.

Detta är ett extra val på inloggningsskärmen. Vanliga Xfce-sessioner kan inte flyttas in i xRDP. Tillägget använder xRDP:s inbyggda inställningar för återanslutning och startar ingen egen tjänst.

## Installera på Ubuntu-datorn

Klona projektet och bygg installationspaketet lokalt. Du behöver Git, Python 3 och `dpkg-deb` (ingår i Ubuntu).

```sh
git clone https://github.com/inqu-lab/vaxla-rdp.git
cd vaxla-rdp
python3 test.py
./build.sh
```

Byggskriptet skapar `dist/vaxla-rdp_1.0.2_all.deb` på din dator.

1. Spara arbetet. Stäng av automatisk och lösenordsfri lokal inloggning. Använd ett personligt konto med lösenord.
2. Begränsa inkommande RDP till ett betrott nät eller VPN. När xRDP installeras kan Ubuntu automatiskt starta en nätverkstjänst som normalt lyssnar på TCP 3389. Exponera inte porten mot internet. Om xRDP redan används, behåll dina brandväggsregler.
3. Kör följande kommandon i projektmappen `vaxla-rdp`. Endast installationen körs med sudo.

```sh
sudo apt install --no-install-recommends ./dist/vaxla-rdp_1.0.2_all.deb
vaxla-rdp aktivera
```

Ubuntu hämtar eventuella saknade beroenden. Om du redan har xRDP och xorgxrdp är normalt FreeRDP den enda nya större komponenten. Aktiveringen kontrollerar inställningarna och skapar ~/startwm.sh för ditt konto. Den skriver inte över befintliga filer eller ändrar /etc/xrdp. Spara certifikatets SHA-256-värde så att du kan jämföra det med fjärrklientens.

4. Logga ut en gång från det gamla skrivbordet. Om du redan har en annan xRDP-session där startfilen behöver bytas, spara arbetet och logga ut från den också. Välj nu **Växla RDP** i sessionsmenyn vid lokal inloggning.
5. Logga in i Ubuntu. När xRDP-rutan visas, välj **Xorg** och logga in med samma användarnamn och lösenord. Öppna dina program här.

## Uppgradera till 1.0.2

Version 1.0.2 använder alla aktiva skärmar vid lokal inloggning. Uppgraderingen behåller din befintliga startfil. Kör i den befintliga projektmappen.

```sh
git pull --ff-only
./build.sh
sudo apt install --no-install-recommends ./dist/vaxla-rdp_1.0.2_all.deb
vaxla-rdp kontroll
```

Bytet gäller vid nästa lokala inloggning. **Om du redan är inne i Växla**, kör `xrdp-dis` i en terminal på det skrivbordet. Det kopplar från visningen utan att stänga programmen. Välj sedan **Växla RDP** lokalt och **Xorg** i den andra inloggningsrutan.

Om du redan är inloggad i vanlig Xfce, spara det lokala arbetet och logga ut från just det skrivbordet. Om du vill behålla det befintliga xRDP-skrivbordet, stäng bara fjärrklientens fönster. Välj **Växla RDP** på datorn och därefter **Xorg** i den andra inloggningsrutan. Två redan öppna skrivbord kan inte slås ihop.

## Anslut på distans

Ange datorns adress i RDP-klienten. Verifiera värdens certifikat. Välj Xorg om du får välja session och använd samma Linuxkonto varje gång. Undvik automatisk återanslutning i fjärrklienten så att den inte försöker ta tillbaka sessionen när du kommer hem. Du kan stänga RDP-fönstret utan att logga ut. **Logga ut i Xfce** avslutar däremot sessionen och kan stänga programmen. Omstart, tjänstestopp och strömavbrott kan också avsluta sessionen.

För att återgå lokalt väljer du Växla RDP igen och loggar in. Välj inte vanlig Xfce för samma konto samtidigt.

## Flera skärmar

Skärmarna väljs på den dator du ansluter från. Varje klient skickar sin egen skärmlayout vid anslutning.

- **Lokalt i Växla** startar FreeRDP med `/multimon` i helskärm. Skärmarna behöver vara aktiva som utökat skrivbord när Växla startar. Om skärmarna är speglade kan FreeRDP uppfatta dem som en enda. Själva xRDP-inloggningsrutan kan visas på endast en skärm.
- **Från Windows** kör du `mstsc /multimon`. Du kan också välja **Visa alternativ → Bildskärm** och markera att alla bildskärmar ska användas.
- **Från Linux** väljer du flerskärmsläge i Remmina eller lägger till `/multimon` i FreeRDP-kommandot.

Om du bara får en skärm, kör `vaxla-rdp kontroll` och `xrandr --listmonitors` i Xfce. Det senare visar de skärmar som sessionen ser. Kontrollera att `allow_multimon=true` finns i avsnittet `[Globals]` i `/etc/xrdp/xrdp.ini`. Växla ändrar inte serverns inställningar. Efter att du har ändrat skärmlayout eller klientinställningar behöver du koppla från och återansluta. Undvik att logga ut från Xfce om du vill behålla dina öppna program.

## Kontrollera skärmskyddet innan du arbetar privat

1. Öppna en textredigerare lokalt i Växla RDP och skriv en ofarlig provrad utan att spara.
2. Anslut på distans. Samma fönster och provrad ska finnas kvar. Kontrollera att den lokala skärmen visar Ubuntus inloggning och kräver lösenord.
3. Skriv en ny rad på distans. Kontrollera alla fysiska skärmar. Den nya raden får inte synas där.
4. Logga in lokalt i Växla RDP igen. Båda raderna ska finnas kvar och fjärrklienten ska tappa anslutningen.

Avbryt privat arbete om något steg misslyckas. Skyddet gäller mot insyn från skärmen. Den som har dina inloggningsuppgifter eller administratörsåtkomst kan fortfarande komma åt skrivbordet.

## Vid problem

Kör `vaxla-rdp kontroll` i en terminal på skrivbordet före och efter övertagandet. Jämför de två första raderna. Kommandot kontrollerar även inställningarna, men kan inte se vad den fysiska skärmen visar.

- Om du hamnar direkt på skrivbordet utan den andra inloggningsrutan och ser exempelvis `DISPLAY=:0  XRDP_SESSION=saknas`, är du sannolikt i vanlig Xfce. Kontrollera sessionsvalet vid nästa lokala inloggning. Kommandot `aktivera` ändrar inte ditt tidigare sessionsval.
- `DISPLAY=:10.0` lokalt och `:11.0` på distans betyder olika X-servrar på samma värd. `:10` och `:10.0` är däremot samma skärm. En enda oförändrad Xfce-process och samma öppna dokument är bra tecken på återanslutning. PID-listan gäller alla kontots Xfce-processer på datorn.
- Om båda visar xRDP men olika X-servrar, kontrollera `sudo grep -E 'created session|reconnected session|starting Xorg' /var/log/xrdp-sesman.log | tail -12`. Vid ett övertagande förväntas `reconnected session`. Loggen kan innehålla användarnamn och IP-adresser. Maskera dem innan du delar den.

- Om en egen ~/startwm.sh redan finns lämnas den orörd. Om den redan startar Xfce och är körbar kan du använda den. Annars behöver du först granska och säkerhetskopiera din befintliga startfil.
- I /etc/xrdp/sesman.ini ska [Sessions] ha Policy=Default och KillDisconnected=false. I [Globals] ska EnableUserWindowManager=true och UserWindowManager=startwm.sh vara satta. Ändringar av xRDP:s globala inställningar berör alla användare.
- Tillägget utgår från en vanlig xRDP-konfiguration med en TCP-port, läsbart publikt certifikat och stöd för TLS. Det läser normalt /etc/xrdp/cert.pem. Om loggen visar att xRDP saknar läsrättighet till Ubuntus standardnyckel, kontrollera gruppen ssl-cert för tjänstekontot xrdp. Ge inte din vanliga användare åtkomst till privatnyckeln.
- Om en ny session skapas i stället för att den gamla återkommer, kontrollera att du valde Xorg och samma konto och att båda klienterna ansluter till samma xRDP-server. Kontrollera även att ingen annan fjärrskrivbordstjänst använder port 3389.

## Avinstallera

Spara arbetet och logga ut i Xfce. Välj ditt tidigare skrivbord på inloggningsskärmen. Kör sedan `vaxla-rdp avaktivera` och `sudo apt remove vaxla-rdp`. Kommandot tar bara bort startfilen om innehållet stämmer med tilläggets mall. xRDP och dess nätverkstjänst lämnas kvar.

## Testomfattning

FreeRDP 2.11.7 och 3.15.0 anslöt med TLS till en lokal xRDP 0.10.1-inloggningsskärm i en virtuell X-server på Debian. Båda visarna stängdes vid serverfrånkoppling. Med två virtuella skärmar på 1280 × 800 rapporterade båda klienterna två skärmar till xRDP. Även en enskild skärm testades. Startfilen för Xfce testades separat. Sessionsmatchningen och hanteringen av en andra klient kontrollerades i källkoden till xRDP och xorgxrdp. Hela övertagandet med autentisering, LightDM och en fysisk Ubuntu-skärm har ännu inte provats.
