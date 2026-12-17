"""Tamil / English switch for the whole voter website.

How it works (no template or view had to change):
* /lang/ta/ or /lang/en/ stores the choice in the session.
* LanguageMiddleware rewrites the finished HTML page when the choice is Tamil.
  Only visible text and a few attributes are translated, never scripts, styles or URLs.
* Text that has no Tamil entry below simply stays in English, so nothing can break.
* The Django admin (/admin/) and the booth API (/api/) are never translated.
"""
import html
import re

from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme

# Whole text-node translations (English text must match exactly, ignoring extra spaces).
DICT = {
    "vote": "வாக்கு",
    "Your": "உங்கள்",
    "Every vote, counted.": "ஒவ்வொரு வாக்கும், எண்ணப்படும்.",
    "Smart Electoral Management": "ஸ்மார்ட் தேர்தல் மேலாண்மை",
    "Your application": "உங்கள் விண்ணப்பம்",
    "Register once, tap your RFID card at the booth and cast a secret ballot. Admins verify every step, and the final count opens only on the day after the election. Simple, secure and transparent.": "ஒரு முறை பதிவு செய்யுங்கள், வாக்குச்சாவடியில் RFID கார்டை தொட்டு ரகசியமாக வாக்களியுங்கள். நிர்வாகிகள் ஒவ்வொரு படியையும் சரிபார்ப்பார்கள்; இறுதி எண்ணிக்கை தேர்தலுக்கு மறுநாள் மட்டுமே திறக்கப்படும். எளிமையானது, பாதுகாப்பானது, வெளிப்படையானது.",
    "Scroll": "கீழே",
    "No link to the voter": "வாக்காளருடன் தொடர்பு இல்லை",
    "Anonymous": "அடையாளமற்றது",
    "Repeat scans blocked": "மீண்டும் ஸ்கேன் தடுக்கப்படும்",
    "Alert": "எச்சரிக்கை",
    "Apply in advance": "முன்கூட்டியே விண்ணப்பிக்கவும்",
    "30 days": "30 நாட்கள்",
    "Next-day results": "மறுநாள் முடிவுகள்",
    "Super admin only": "சூப்பர் அட்மின் மட்டும்",
    "Day +1": "நாள் +1",
    "Ready to cast your vote?": "வாக்களிக்கத் தயாரா?",
    "Apply today and be verified before election day.": "இன்றே விண்ணப்பித்து, தேர்தல் நாளுக்கு முன் சரிபார்க்கப்படுங்கள்.",
    "Apply now": "இப்போதே விண்ணப்பியுங்கள்",
    "TRY IT YOURSELF": "நீங்களே முயற்சி செய்யுங்கள்",
    "Practice on the booth machine": "வாக்குச்சாவடி இயந்திரத்தில் பயிற்சி",
    "This is a practice machine with demo candidates. No vote is recorded.": "இது மாதிரி வேட்பாளர்களுடன் கூடிய பயிற்சி இயந்திரம். எந்த வாக்கும் பதிவாகாது.",
    "Tap the card on the reader.": "ரீடரில் கார்டை தொடவும்.",
    "Drag the card onto the reader.": "கார்டை ரீடரின் மேல் இழுத்து வைக்கவும்.",
    "Place the card on the reader": "கார்டை ரீடரில் வைக்கவும்",
    "Voter RFID card. Drag it onto the reader.": "வாக்காளர் RFID கார்டு. அதை ரீடரின் மேல் இழுத்து வைக்கவும்.",
    "Press a candidate number.": "வேட்பாளர் எண்ணை அழுத்தவும்.",
    "Press # to confirm, or * to go back.": "உறுதிசெய்ய # அல்லது பின்செல்ல * அழுத்தவும்.",
    "DEMO": "மாதிரி",
    "Tap the card": "கார்டை தொடவும்",
    "DEMO SLIP": "மாதிரி சீட்டு",
    "Constituency: Demo": "தொகுதி: மாதிரி",
    "QUESTIONS": "கேள்விகள்",
    "Good to know": "தெரிந்து கொள்ளுங்கள்",
    "Who can vote?": "யார் வாக்களிக்கலாம்?",
    "Anyone who is 18 or older on the election date and has been approved by the administrator.": "தேர்தல் நாளில் 18 வயது அல்லது அதற்கு மேல் இருந்து, நிர்வாகியால் அங்கீகரிக்கப்பட்ட அனைவரும்.",
    "Which documents do I need?": "என்ன ஆவணங்கள் தேவை?",
    "Your Aadhaar card. New voters also upload the 10th and 12th mark sheets. If you already have a Voter ID, use Register with Voter ID.": "உங்கள் ஆதார் அட்டை. புதிய வாக்காளர்கள் 10 மற்றும் 12-ஆம் வகுப்பு மதிப்பெண் சான்றிதழ்களையும் பதிவேற்ற வேண்டும். ஏற்கனவே வாக்காளர் அடையாள எண் இருந்தால் 'வாக்காளர் எண்ணுடன் பதிவு' பயன்படுத்தவும்.",
    "When can I log in?": "எப்போது உள்நுழையலாம்?",
    "After the administrator verifies your documents. Until then the login page shows that your application is waiting for approval.": "நிர்வாகி உங்கள் ஆவணங்களைச் சரிபார்த்த பிறகு. அதுவரை உங்கள் விண்ணப்பம் அங்கீகாரத்திற்காக காத்திருப்பதாக உள்நுழைவு பக்கம் காட்டும்.",
    "What if I will be away from my constituency?": "நான் என் தொகுதியில் இல்லாவிட்டால் என்ன செய்வது?",
    "Send an outstation voting request before the last date. If it is approved, you vote at the booth given to you.": "கடைசி தேதிக்கு முன் வெளியூர் வாக்களிப்பு கோரிக்கை அனுப்புங்கள். அங்கீகரிக்கப்பட்டால், உங்களுக்கு வழங்கப்பட்ட வாக்குச்சாவடியில் வாக்களிக்கலாம்.",
    "Can I vote more than once?": "ஒன்றுக்கு மேற்பட்ட முறை வாக்களிக்கலாமா?",
    "No. One card gives one vote. A second scan is refused and the administrator is alerted.": "இல்லை. ஒரு கார்டுக்கு ஒரு வாக்கு. இரண்டாவது ஸ்கேன் மறுக்கப்பட்டு நிர்வாகிக்கு எச்சரிக்கை செல்லும்.",
    "FOR EVERY VOTER": "ஒவ்வொரு வாக்காளருக்கும்",
    "Everything you need, in one place": "தேவையான அனைத்தும், ஒரே இடத்தில்",
    "Apply online": "ஆன்லைனில் விண்ணப்பம்",
    "A simple three-step application with your Aadhaar card and mark sheets.": "ஆதார் அட்டை மற்றும் மதிப்பெண் சான்றிதழ்களுடன் எளிய மூன்று படி விண்ணப்பம்.",
    "Age checked": "வயது சரிபார்ப்பு",
    "Only voters who are 18 or older on election day are approved.": "தேர்தல் நாளில் 18 வயது அல்லது அதற்கு மேல் உள்ள வாக்காளர்கள் மட்டுமே அங்கீகரிக்கப்படுவர்.",
    "Outstation voting": "வெளியூர் வாக்களிப்பு",
    "Working in another district? Request to vote there. When approved, your booth and time reach you by SMS and email.": "வேறு மாவட்டத்தில் பணிபுரிகிறீர்களா? அங்கேயே வாக்களிக்க கோரிக்கை அனுப்புங்கள். அங்கீகரிக்கப்பட்டதும் உங்கள் வாக்குச்சாவடியும் நேரமும் SMS மற்றும் மின்னஞ்சலில் வரும்.",
    "Change requests": "மாற்ற கோரிக்கைகள்",
    "Ask to change your name, address or booth with Aadhaar proof.": "ஆதார் சான்றுடன் உங்கள் பெயர், முகவரி அல்லது வாக்குச்சாவடியை மாற்ற கோருங்கள்.",
    "Raise a complaint and read the administrator's reply.": "புகார் அளித்து நிர்வாகியின் பதிலைப் படியுங்கள்.",
    "SMS and email updates": "SMS மற்றும் மின்னஞ்சல் அறிவிப்புகள்",
    "Every approval and decision is sent to you.": "ஒவ்வொரு அங்கீகாரமும் முடிவும் உங்களுக்கு அனுப்பப்படும்.",
    "Tamil and English": "தமிழ் மற்றும் ஆங்கிலம்",
    "Switch the whole site between Tamil and English at any time.": "எப்போது வேண்டுமானாலும் முழு இணையதளத்தையும் தமிழ் அல்லது ஆங்கிலத்திற்கு மாற்றலாம்.",
    "Smart Electoral Management System": "ஸ்மார்ட் தேர்தல் மேலாண்மை அமைப்பு",
    "A vote that": "ஒரு வாக்கு",
    "counts": "கணக்கிடப்படும்",
    "stays secret": "ரகசியமாக இருக்கும்",
    "is verified": "சரிபார்க்கப்படும்",
    "Apply online, get verified by the administrator and vote with your RFID card at your own booth.": "ஆன்லைனில் விண்ணப்பியுங்கள், நிர்வாகியால் சரிபார்க்கப்படுங்கள், உங்கள் வாக்குச்சாவடியில் RFID கார்டுடன் வாக்களியுங்கள்.",
    "Register with Voter ID": "வாக்காளர் எண்ணுடன் பதிவு",
    "Scan": "ஸ்கேன்",
    "Choose": "தேர்வு",
    "Confirm": "உறுதி",
    "Slip": "சீட்டு",
    "Days": "நாட்கள்",
    "Hours": "மணி",
    "Mins": "நிமி",
    "Secs": "வினாடி",
    "Scroll down": "கீழே செல்லவும்",
    "YOUR JOURNEY": "உங்கள் பயணம்",
    "From application to vote": "விண்ணப்பம் முதல் வாக்கு வரை",
    "Five clear steps. Everything before election day happens online.": "ஐந்து தெளிவான படிகள். தேர்தல் நாளுக்கு முன் அனைத்தும் ஆன்லைனில் நடக்கும்.",
    "Fill the three-step form and upload your Aadhaar card and mark sheets.": "மூன்று படி படிவத்தை நிரப்பி ஆதார் அட்டை மற்றும் மதிப்பெண் சான்றிதழ்களை பதிவேற்றுங்கள்.",
    "Get verified": "சரிபார்ப்பு",
    "The administrator checks your documents and age, then sets your constituency and booth.": "நிர்வாகி உங்கள் ஆவணங்களையும் வயதையும் சரிபார்த்து, தொகுதியையும் வாக்குச்சாவடியையும் நிர்ணயிப்பார்.",
    "Link your RFID card": "RFID கார்டு இணைப்பு",
    "Your card is linked to your Voter ID. After approval you can log in and follow your status.": "உங்கள் கார்டு வாக்காளர் எண்ணுடன் இணைக்கப்படும். அங்கீகாரத்திற்குப் பின் உள்நுழைந்து நிலையை அறியலாம்.",
    "Scan at your booth": "வாக்குச்சாவடியில் ஸ்கேன்",
    "On election day, tap your card. The date, your booth and the one-vote rule are checked at once.": "தேர்தல் நாளில் கார்டை தொடுங்கள். தேதி, உங்கள் வாக்குச்சாவடி, ஒரு வாக்கு விதி ஆகியவை உடனே சரிபார்க்கப்படும்.",
    "Press your candidate's number, confirm with #, and collect your slip.": "வேட்பாளர் எண்ணை அழுத்தி, # மூலம் உறுதிசெய்து, சீட்டைப் பெறுங்கள்.",
    "SECRET BALLOT": "ரகசிய வாக்கு",
    "Your choice stays yours": "உங்கள் தேர்வு உங்களுடையதே",
    "The system keeps two separate records. One shows that you voted. The other holds the votes. Nothing connects them.": "அமைப்பு இரண்டு தனி பதிவுகளை வைத்திருக்கிறது. ஒன்று நீங்கள் வாக்களித்தீர்கள் என்பதைக் காட்டும். மற்றொன்று வாக்குகளைக் கொண்டிருக்கும். இரண்டையும் இணைக்க எதுவும் இல்லை.",
    "The slip shows only a transaction ID and constituency.": "சீட்டில் பரிவர்த்தனை எண்ணும் தொகுதியும் மட்டுமே இருக்கும்.",
    "A second scan of the same card is refused.": "அதே கார்டின் இரண்டாவது ஸ்கேன் மறுக்கப்படும்.",
    "A scan at the wrong booth is refused and flagged.": "தவறான வாக்குச்சாவடியில் ஸ்கேன் செய்தால் மறுக்கப்பட்டு குறிக்கப்படும்.",
    "Two separate records: who voted and what was chosen": "இரண்டு தனி பதிவுகள்: யார் வாக்களித்தார், எதைத் தேர்ந்தெடுத்தார்",
    "You": "நீங்கள்",
    "Voter record": "வாக்காளர் பதிவு",
    "Only says that you voted": "நீங்கள் வாக்களித்தீர்கள் என்று மட்டும் கூறும்",
    "Ballot box": "வாக்குப்பெட்டி",
    "Only counts the votes": "வாக்குகளை மட்டும் எண்ணும்",
    # ---- navigation / common
    "Skip to content": "உள்ளடக்கத்திற்குச் செல்",
    "Home": "முகப்பு",
    "How to vote": "வாக்களிக்கும் முறை",
    "My dashboard": "என் டாஷ்போர்டு",
    "Admin panel": "நிர்வாகப் பக்கம்",
    "Control room": "கட்டுப்பாட்டு அறை",
    "Logout": "வெளியேறு",
    "Super admin": "சூப்பர் அட்மின்",
    "Login": "உள்நுழை",
    "Register": "பதிவு செய்",
    "Apply": "விண்ணப்பி",
    "Already have a Voter ID?": "ஏற்கனவே வாக்காளர் ஐடி உள்ளதா?",
    "Register with your Voter ID": "உங்கள் வாக்காளர் ஐடியுடன் பதிவு செய்யுங்கள்",
    "Existing voter registration": "ஏற்கனவே உள்ள வாக்காளர் பதிவு",
    "Already have a Voter ID? Register here. After the administrator verifies your details you can log in with your Voter ID and password.":
        "ஏற்கனவே வாக்காளர் ஐடி உள்ளதா? இங்கே பதிவு செய்யுங்கள். நிர்வாகி உங்கள் விவரங்களைச் சரிபார்த்த பிறகு வாக்காளர் ஐடி மற்றும் கடவுச்சொல்லுடன் உள்நுழையலாம்.",
    "Your existing Voter ID": "உங்களின் தற்போதைய வாக்காளர் ஐடி",
    "Enter your Voter ID (6 to 20 letters or digits).": "உங்கள் வாக்காளர் ஐடியை உள்ளிடுங்கள் (6 முதல் 20 எழுத்துகள் அல்லது இலக்கங்கள்).",
    "This Voter ID is already registered. Please log in.": "இந்த வாக்காளர் ஐடி ஏற்கனவே பதிவு செய்யப்பட்டுள்ளது. உள்நுழையவும்.",
    "Back": "பின்செல்",
    "Constituency (for address change)": "தொகுதி (முகவரி மாற்றத்திற்கு)",
    "Booth (for address change)": "வாக்குச்சாவடி (முகவரி மாற்றத்திற்கு)",
    "This booth does not belong to the selected constituency.": "இந்த வாக்குச்சாவடி தேர்ந்தெடுத்த தொகுதிக்கு உரியது அல்ல.",
    "Apply here": "இங்கே விண்ணப்பியுங்கள்",
    "Voter application": "வாக்காளர் விண்ணப்பம்",
    "Application received": "விண்ணப்பம் பெறப்பட்டது",
    "Your Voter ID": "உங்கள் வாக்காளர் ஐடி",
    "Note down this Voter ID. Wait for approval. You can log in only after the administrator verifies your documents.":
        "இந்த வாக்காளர் ஐடியைக் குறித்துக் கொள்ளுங்கள். ஒப்புதலுக்குக் காத்திருக்கவும். நிர்வாகி உங்கள் ஆவணங்களைச் சரிபார்த்த பிறகே உள்நுழைய முடியும்.",
    "Go to login": "உள்நுழைவுக்குச் செல்",
    "Application under review": "விண்ணப்பம் பரிசீலனையில் உள்ளது",
    "Your application is waiting for approval. You can log in after the administrator verifies your documents.":
        "உங்கள் விண்ணப்பம் ஒப்புதலுக்காகக் காத்திருக்கிறது. நிர்வாகி உங்கள் ஆவணங்களைச் சரிபார்த்த பிறகு உள்நுழையலாம்.",
    "Application not approved": "விண்ணப்பம் ஏற்கப்படவில்லை",
    "Voter Portal": "வாக்காளர் சேவை மையம்",
    "Cancel": "ரத்து செய்",
    "Username": "பயனர் பெயர்",
    "Password": "கடவுச்சொல்",
    "Confirm password": "கடவுச்சொல்லை உறுதிசெய்",
    "Voter ID": "வாக்காளர் ஐடி",
    "Address": "முகவரி",
    "Status": "நிலை",
    "Pending": "நிலுவையில்",
    "Approved": "அனுமதிக்கப்பட்டது",
    "Rejected": "நிராகரிக்கப்பட்டது",
    "Open": "திறந்தது",
    "Resolved": "தீர்க்கப்பட்டது",
    "Male": "ஆண்",
    "Female": "பெண்",
    "Other": "மற்றவை",
    "Name change": "பெயர் மாற்றம்",
    "Address change": "முகவரி மாற்றம்",
    "Booth change": "வாக்குச்சாவடி மாற்றம்",
    "Note": "குறிப்பு",
    "Voter": "வாக்காளர்",
    "Type": "வகை",
    "District": "மாவட்டம்",
    "Subject": "தலைப்பு",
    "Message": "செய்தி",
    "Reply": "பதில்",
    "Time slot": "நேர ஒதுக்கீடு",
    "Booth": "வாக்குச்சாவடி",
    "Time": "நேரம்",
    "From": "இருந்து",
    "To": "வரை",
    "Reason": "காரணம்",
    "Old booth": "பழைய வாக்குச்சாவடி",
    "New booth": "புதிய வாக்குச்சாவடி",
    "New value": "புதிய மதிப்பு",
    "Date of birth": "பிறந்த தேதி",
    "Constituency": "தொகுதி",
    "Election": "தேர்தல்",
    # ---- home
    "A VOTE THAT COUNTS": "எண்ணப்படும் ஒரு வாக்கு",
    "Register.": "பதிவு செய்யுங்கள்.",
    "Verify.": "சரிபார்க்கப்படுங்கள்.",
    "Vote.": "வாக்களியுங்கள்.",
    "Voter services and RFID voting, in one system.": "வாக்காளர் சேவைகளும் RFID வாக்களிப்பும், ஒரே அமைப்பில்.",
    "Register, request changes, apply for outstation voting, and vote at the booth with your RFID card.":
        "பதிவு செய்யுங்கள், மாற்றங்களைக் கோருங்கள், வெளியூர் வாக்களிப்புக்கு விண்ணப்பியுங்கள், உங்கள் RFID அட்டையால் வாக்குச்சாவடியில் வாக்களியுங்கள்.",
    "eligible voters": "தகுதியுள்ள வாக்காளர்கள்",
    "card at booth": "வாக்குச்சாவடியில் அட்டை",
    "Secret": "ரகசிய",
    "ballot": "வாக்குச்சீட்டு",
    "Active now": "இப்போது நடைபெறுகிறது",
    "No active election": "செயலில் உள்ள தேர்தல் இல்லை",
    "Check back soon": "விரைவில் மீண்டும் பாருங்கள்",
    "Secret ballot": "ரகசிய வாக்குப்பதிவு",
    "Slip shows only ID and constituency": "சீட்டில் ஐடி மற்றும் தொகுதி மட்டுமே இருக்கும்",
    "One card, one vote": "ஒரு அட்டை, ஒரு வாக்கு",
    "Checked at the booth": "வாக்குச்சாவடியில் சரிபார்க்கப்படும்",
    "is active.": "செயலில் உள்ளது.",
    "Election date:": "தேர்தல் தேதி:",
    "STEP BY STEP": "படிப்படியாக",
    "How it works": "இது எப்படி செயல்படுகிறது",
    "Upload Aadhaar and mark sheets. You receive a system Voter ID.":
        "ஆதார் மற்றும் மதிப்பெண் சான்றிதழ்களைப் பதிவேற்றுங்கள். கணினி உங்களுக்கு வாக்காளர் ஐடி வழங்கும்.",
    "Get approved": "அனுமதி பெறுங்கள்",
    "Admin verifies and assigns your constituency and booth.":
        "நிர்வாகி சரிபார்த்து உங்கள் தொகுதியையும் வாக்குச்சாவடியையும் ஒதுக்குவார்.",
    "Scan card": "அட்டையை ஸ்கேன் செய்",
    "Tap your RFID card at the booth. Eligibility is checked.":
        "வாக்குச்சாவடியில் உங்கள் RFID அட்டையைத் தட்டுங்கள். தகுதி சரிபார்க்கப்படும்.",
    "Vote": "வாக்களி",
    "Choose on the keypad, confirm with #, collect the slip.":
        "கீபேடில் தேர்வு செய்து, # அழுத்தி உறுதி செய்து, சீட்டைப் பெறுங்கள்.",
    "AT THE BOOTH": "வாக்குச்சாவடியில்",
    "Tap. Choose. Confirm.": "தட்டுங்கள். தேர்வு செய்யுங்கள். உறுதி செய்யுங்கள்.",
    "Scan your RFID card": "உங்கள் RFID அட்டையை ஸ்கேன் செய்யுங்கள்",
    "Tap the card on the reader. Eligibility and the one-vote rule are checked instantly.":
        "அட்டையை ரீடரில் தட்டுங்கள். தகுதியும் ஒரு வாக்கு விதியும் உடனே சரிபார்க்கப்படும்.",
    "Choose and confirm": "தேர்வு செய்து உறுதி செய்யுங்கள்",
    "Press your candidate's number on the keypad, then confirm with #.":
        "கீபேடில் உங்கள் வேட்பாளரின் எண்ணை அழுத்தி, பின் # மூலம் உறுதி செய்யுங்கள்.",
    "Collect your slip": "உங்கள் சீட்டைப் பெறுங்கள்",
    "The slip shows a transaction ID and constituency, never who you voted for.":
        "சீட்டில் பரிவர்த்தனை ஐடியும் தொகுதியும் மட்டுமே இருக்கும்; யாருக்கு வாக்களித்தீர்கள் என்பது ஒருபோதும் இருக்காது.",
    # ---- login / super admin login
    "Voter portal": "வாக்காளர் சேவை மையம்",
    "Use your system Voter ID as username": "உங்கள் வாக்காளர் ஐடியையே பயனர் பெயராகப் பயன்படுத்துங்கள்",
    "Track registration and requests": "பதிவு மற்றும் கோரிக்கைகளைக் கண்காணியுங்கள்",
    "Apply for booth change or outstation voting": "வாக்குச்சாவடி மாற்றம் அல்லது வெளியூர் வாக்களிப்புக்கு விண்ணப்பியுங்கள்",
    "Voter / administrator login": "வாக்காளர் / நிர்வாகி உள்நுழைவு",
    "New voter?": "புதிய வாக்காளரா?",
    "Register here": "இங்கே பதிவு செய்யுங்கள்",
    "Only the super admin can open the control room": "சூப்பர் அட்மின் மட்டுமே கட்டுப்பாட்டு அறையைத் திறக்க முடியும்",
    "Login opens only on the day after the election": "தேர்தலுக்கு மறுநாள் மட்டுமே உள்நுழைவு திறக்கும்",
    "Counts are by candidate and constituency; votes are never linked to a voter":
        "எண்ணிக்கை வேட்பாளர் மற்றும் தொகுதி வாரியாக; வாக்குகள் எந்த வாக்காளருடனும் இணைக்கப்படுவதில்லை",
    "Before polling day": "வாக்குப்பதிவுக்கு முன்",
    "At the booth": "வாக்குச்சாவடியில்",
    "After you vote": "வாக்களித்த பிறகு",
    "Your photo": "உங்கள் புகைப்படம்",
    "Needed to check your face at the booth": "வாக்குச்சாவடியில் உங்கள் முகத்தைச் சரிபார்க்கத் தேவை",
    "Voice": "குரல்",
    "Look straight": "நேராகப் பாருங்கள்",
    "Turn one side": "ஒரு பக்கம் திரும்புங்கள்",
    "Turn other side": "மறு பக்கம் திரும்புங்கள்",
    "Hold still": "அசையாமல் இருங்கள்",
    "Start camera": "கேமராவைத் தொடங்கு",
    "Take again": "மீண்டும் எடு",
    "Sit in good light, face the camera and follow the voice. No cap, mask or dark glasses.": "நல்ல வெளிச்சத்தில் அமர்ந்து, கேமராவைப் பாருங்கள், குரல் சொல்வதைப் பின்பற்றுங்கள். தொப்பி, முகக்கவசம், கருப்பு கண்ணாடி வேண்டாம்.",
    "Your photo is verified": "உங்கள் புகைப்படம் சரிபார்க்கப்பட்டது",
    "Submitted, waiting for admin": "சமர்ப்பிக்கப்பட்டது, நிர்வாகியின் சரிபார்ப்புக்காகக் காத்திருக்கிறது",
    "Photo received": "புகைப்படம் பெறப்பட்டது",
    "Rejected, upload again": "நிராகரிக்கப்பட்டது, மீண்டும் பதிவேற்றவும்",
    "Update needed": "புதுப்பிக்க வேண்டும்",
    "Photo needed": "புகைப்படம் தேவை",
    "Upload your photo": "உங்கள் புகைப்படத்தைப் பதிவேற்றுங்கள்",
    "Upload photo": "புகைப்படம் பதிவேற்று",
    "Photo upload is closed for this election.": "இந்தத் தேர்தலுக்கான புகைப்பட பதிவேற்றம் மூடப்பட்டுள்ளது.",
    "Submit photo": "புகைப்படத்தைச் சமர்ப்பி",
    "Camera not working? Choose a photo file": "கேமரா வேலை செய்யவில்லையா? புகைப்படக் கோப்பைத் தேர்ந்தெடுக்கவும்",
    "Photo received. The administrator will verify it.": "புகைப்படம் பெறப்பட்டது. நிர்வாகி சரிபார்ப்பார்.",
    "Your photo is verified.": "உங்கள் புகைப்படம் சரிபார்க்கப்பட்டது.",
    "Your photo was not accepted. Please upload it again.": "உங்கள் புகைப்படம் ஏற்கப்படவில்லை. மீண்டும் பதிவேற்றவும்.",
    "Your photo is already verified for this election.": "இந்தத் தேர்தலுக்கு உங்கள் புகைப்படம் ஏற்கனவே சரிபார்க்கப்பட்டுள்ளது.",
    "The photo is too large. Please use a photo under 2 MB.": "புகைப்படம் மிகப் பெரியது. 2 MB-க்குள் உள்ள புகைப்படத்தைப் பயன்படுத்தவும்.",
    "Please use a JPG or PNG photo.": "JPG அல்லது PNG புகைப்படத்தைப் பயன்படுத்தவும்.",
    "Please take or choose a photo.": "புகைப்படம் எடுக்கவும் அல்லது தேர்ந்தெடுக்கவும்.",
    "Contact and address": "தொடர்பு மற்றும் முகவரி",
    "Documents": "ஆவணங்கள்",
    "Super admin login": "சூப்பர் அட்மின் உள்நுழைவு",
    "Voter card": "வாக்காளர் அட்டை",
    "Applied": "விண்ணப்பம்",
    "Verified": "சரிபார்ப்பு",
    "RFID mapped": "RFID இணைப்பு",
    "Voted": "வாக்களிப்பு",
    "Locked": "பூட்டப்பட்டது",
    "Name / address": "பெயர் / முகவரி",
    "Outstation request is locked": "வெளியூர் வாக்கு கோரிக்கை பூட்டப்பட்டுள்ளது",
    "Outstation voting requests are closed for this election.": "இந்தத் தேர்தலுக்கான வெளியூர் வாக்கு கோரிக்கைகள் மூடப்பட்டுள்ளன.",
    "Outstation voting request (locked)": "வெளியூர் வாக்கு கோரிக்கை (பூட்டப்பட்டது)",
    "Changes are locked": "மாற்றங்கள் பூட்டப்பட்டுள்ளன",
    "Name, address and booth changes are closed for this election.": "இந்தத் தேர்தலுக்கான பெயர், முகவரி, வாக்குச்சாவடி மாற்றங்கள் மூடப்பட்டுள்ளன.",
    "Back to dashboard": "டாஷ்போர்டுக்குத் திரும்பு",
    "Booth change request (locked)": "வாக்குச்சாவடி மாற்றம் (பூட்டப்பட்டது)",
    "Name / address change (locked)": "பெயர் / முகவரி மாற்றம் (பூட்டப்பட்டது)",
    "PIN code": "அஞ்சல் குறியீடு (PIN)",
    "Enter the 6-digit PIN code of your address.": "உங்கள் முகவரியின் 6 இலக்க PIN குறியீட்டை உள்ளிடவும்.",
    "This PIN code is not served by any constituency in this system.": "இந்த PIN குறியீடு எந்த தொகுதிக்கும் இணைக்கப்படவில்லை.",
    "PIN code of the new address (address change)": "புதிய முகவரியின் PIN குறியீடு (முகவரி மாற்றம்)",
    "Enter the PIN code of the new address.": "புதிய முகவரியின் PIN குறியீட்டை உள்ளிடவும்.",
    "Control room login is open today.": "கட்டுப்பாட்டு அறை உள்நுழைவு இன்று திறந்துள்ளது.",
    "It opens on the day after the election.": "தேர்தலுக்கு மறுநாள் திறக்கும்.",
    "(the day after the election).": "(தேர்தலுக்கு மறுநாள்).",
    "Login to control room": "கட்டுப்பாட்டு அறையில் உள்நுழை",
    "Invalid super admin username or password.": "சூப்பர் அட்மின் பயனர் பெயர் அல்லது கடவுச்சொல் தவறு.",
    "Super admin login is allowed only on the day after the election.":
        "சூப்பர் அட்மின் உள்நுழைவு தேர்தலுக்கு மறுநாள் மட்டுமே அனுமதிக்கப்படும்.",
    "Control room is only for the super admin. Please log in here.":
        "கட்டுப்பாட்டு அறை சூப்பர் அட்மினுக்கு மட்டுமே. இங்கே உள்நுழையுங்கள்.",
    "Control room is available only on the day after the election.":
        "கட்டுப்பாட்டு அறை தேர்தலுக்கு மறுநாள் மட்டுமே கிடைக்கும்.",
    "Please use the super admin login page.": "சூப்பர் அட்மின் உள்நுழைவு பக்கத்தைப் பயன்படுத்துங்கள்.",
    "Please enter a correct Voter ID and password. Note that both fields may be case-sensitive.":
        "சரியான வாக்காளர் ஐடி மற்றும் கடவுச்சொல்லை உள்ளிடுங்கள். இரண்டிலும் பெரிய/சிறிய எழுத்து வேறுபாடு இருக்கலாம்.",
    "This field is required.": "இந்தப் புலம் அவசியம்.",
    # ---- register
    "Already a member?": "ஏற்கனவே உறுப்பினரா?",
    "Sign in": "உள்நுழை",
    "Sign up": "பதிவு செய்",
    "Basic Details": "அடிப்படை விவரங்கள்",
    "Contact Details": "தொடர்பு விவரங்கள்",
    "Verification": "சரிபார்ப்பு",
    "← Back": "← பின்செல்",
    "Save & Continue": "சேமித்து தொடர்",
    "Voter registration": "வாக்காளர் பதிவு",
    "You must be 18 or older on the election date. Upload your Aadhaar card, 10th mark sheet and 12th mark sheet. The administrator will set your constituency from your Aadhaar address.":
        "தேர்தல் நாளில் உங்களுக்கு 18 வயது அல்லது அதற்கு மேல் இருக்க வேண்டும். ஆதார் அட்டை, 10-ஆம் வகுப்பு மற்றும் 12-ஆம் வகுப்பு மதிப்பெண் சான்றிதழ்களைப் பதிவேற்றுங்கள். உங்கள் ஆதார் முகவரியின்படி நிர்வாகி தொகுதியை ஒதுக்குவார்.",
    "Full name": "முழு பெயர்",
    "Gender": "பாலினம்",
    "Aadhaar card": "ஆதார் அட்டை",
    "10th mark sheet": "10-ஆம் வகுப்பு மதிப்பெண் சான்றிதழ்",
    "12th mark sheet": "12-ஆம் வகுப்பு மதிப்பெண் சான்றிதழ்",
    "Mobile number (10 digits)": "மொபைல் எண் (10 இலக்கங்கள்)",
    "Email (notifications are sent here)": "மின்னஞ்சல் (அறிவிப்புகள் இங்கே அனுப்பப்படும்)",
    "I declare that I am an Indian citizen, the details are true, and I am not registered as a voter anywhere else.":
        "நான் இந்தியக் குடிமகன்/குடிமகள் என்றும், விவரங்கள் உண்மை என்றும், வேறு எங்கும் வாக்காளராகப் பதிவு செய்யவில்லை என்றும் உறுதியளிக்கிறேன்.",
    "Enter a 10-digit mobile number.": "10 இலக்க மொபைல் எண்ணை உள்ளிடுங்கள்.",
    "Date of birth cannot be in the future.": "பிறந்த தேதி எதிர்காலமாக இருக்கக்கூடாது.",
    "Passwords do not match.": "கடவுச்சொற்கள் பொருந்தவில்லை.",
    "Enter a valid email address.": "சரியான மின்னஞ்சல் முகவரியை உள்ளிடுங்கள்.",
    "Enter a valid date.": "சரியான தேதியை உள்ளிடுங்கள்.",
    "Registration received.": "பதிவு பெறப்பட்டது.",
    # ---- requests / forms
    "Booth change request": "வாக்குச்சாவடி மாற்றக் கோரிக்கை",
    "Name / address change": "பெயர் / முகவரி மாற்றம்",
    "Register a complaint": "புகார் பதிவு செய்",
    "Submit complaint": "புகாரைச் சமர்ப்பி",
    "Send request": "கோரிக்கையை அனுப்பு",
    "Outstation (temporary) voting request": "வெளியூர் (தற்காலிக) வாக்களிப்பு கோரிக்கை",
    "Request sent to the administrator.": "கோரிக்கை நிர்வாகிக்கு அனுப்பப்பட்டது.",
    "Complaint registered.": "புகார் பதிவு செய்யப்பட்டது.",
    "Outstation voting request sent. You will be notified after review.":
        "வெளியூர் வாக்களிப்பு கோரிக்கை அனுப்பப்பட்டது. பரிசீலனைக்குப் பின் உங்களுக்குத் தெரிவிக்கப்படும்.",
    "What do you want to change?": "எதை மாற்ற விரும்புகிறீர்கள்?",
    "New name / new address / reason for booth change": "புதிய பெயர் / புதிய முகவரி / வாக்குச்சாவடி மாற்றத்திற்கான காரணம்",
    "New booth (for booth change, inside your constituency)": "புதிய வாக்குச்சாவடி (வாக்குச்சாவடி மாற்றத்திற்கு, உங்கள் தொகுதிக்குள்)",
    "Proof (required for address change; optional for booth change)": "ஆதாரம் (முகவரி மாற்றத்திற்கு அவசியம்; வாக்குச்சாவடி மாற்றத்திற்கு விருப்பம்)",
    "Reason for the booth change (for example health or distance)": "வாக்குச்சாவடி மாற்றத்திற்கான காரணம் (எ.கா. உடல்நலம் அல்லது தூரம்)",
    "New booth (only booths of your own constituency)": "புதிய வாக்குச்சாவடி (உங்கள் தொகுதியின் வாக்குச்சாவடிகள் மட்டும்)",
    "Proof (optional, for example a medical certificate)": "ஆதாரம் (விருப்பம், எ.கா. மருத்துவச் சான்றிதழ்)",
    "New name / new address": "புதிய பெயர் / புதிய முகவரி",
    "District where you want to vote": "நீங்கள் வாக்களிக்க விரும்பும் மாவட்டம்",
    "Temp address": "தற்காலிக முகவரி",
    "Proof": "ஆதாரம்",
    "Enter the new value.": "புதிய மதிப்பை உள்ளிடுங்கள்.",
    "Select the new booth.": "புதிய வாக்குச்சாவடியைத் தேர்ந்தெடுங்கள்.",
    "Enter the reason (for example health or distance).": "காரணத்தை உள்ளிடுங்கள் (எ.கா. உடல்நலம் அல்லது தூரம்).",
    "Upload an address proof (rent agreement / utility bill / Aadhaar).": "முகவரி ஆதாரத்தைப் பதிவேற்றுங்கள் (வாடகை ஒப்பந்தம் / மின் கட்டணம் / ஆதார்).",
    "You already have a pending request of this type.": "இந்த வகை கோரிக்கை ஏற்கனவே நிலுவையில் உள்ளது.",
    "There is no active election right now.": "இப்போது செயலில் உள்ள தேர்தல் இல்லை.",
    "You already have a pending or approved outstation request for this election.":
        "இந்தத் தேர்தலுக்கு உங்களுக்கு ஏற்கனவே நிலுவையில் அல்லது அனுமதிக்கப்பட்ட வெளியூர் கோரிக்கை உள்ளது.",
    "Your registration is not approved yet. You can use this after the administrator verifies your age proof.":
        "உங்கள் பதிவு இன்னும் அனுமதிக்கப்படவில்லை. நிர்வாகி உங்கள் வயது ஆதாரத்தைச் சரிபார்த்த பின் இதைப் பயன்படுத்தலாம்.",
    "This account is not linked to a voter record.": "இந்தக் கணக்கு வாக்காளர் பதிவுடன் இணைக்கப்படவில்லை.",
    # ---- dashboard
    "Registration pending.": "பதிவு நிலுவையில் உள்ளது.",
    "The administrator is verifying your documents (18+) and will set your constituency. Outstation and change requests open after approval.":
        "நிர்வாகி உங்கள் ஆவணங்களைச் (18+) சரிபார்த்து தொகுதியை ஒதுக்குவார். அனுமதிக்குப் பின் வெளியூர் மற்றும் மாற்றக் கோரிக்கைகள் திறக்கப்படும்.",
    "Registration rejected.": "பதிவு நிராகரிக்கப்பட்டது.",
    "Vote recorded": "வாக்கு பதிவாகிவிட்டது",
    "Not voted yet": "இன்னும் வாக்களிக்கவில்லை",
    "Will be set by the administrator": "நிர்வாகி ஒதுக்குவார்",
    "Home district": "சொந்த மாவட்டம்",
    "You vote in": "நீங்கள் வாக்களிக்கும் இடம்",
    "Outstation": "வெளியூர்",
    "Polling booth": "வாக்குச்சாவடி",
    "Any booth of your district": "உங்கள் மாவட்டத்தின் எந்த வாக்குச்சாவடியும்",
    "RFID card": "RFID அட்டை",
    "Not mapped yet. The administrator will map your card.": "இன்னும் இணைக்கப்படவில்லை. நிர்வாகி உங்கள் அட்டையை இணைப்பார்.",
    "Date:": "தேதி:",
    "How to vote / வாக்களிப்பது எப்படி": "வாக்களிக்கும் முறை",
    "Outstation voting request": "வெளியூர் வாக்களிப்பு கோரிக்கை",
    "Booth change requests": "வாக்குச்சாவடி மாற்றக் கோரிக்கைகள்",
    "No booth change requests yet.": "இதுவரை வாக்குச்சாவடி மாற்றக் கோரிக்கைகள் இல்லை.",
    "Outstation voting requests": "வெளியூர் வாக்களிப்பு கோரிக்கைகள்",
    "No requests yet.": "இதுவரை கோரிக்கைகள் இல்லை.",
    "Name / address change requests": "பெயர் / முகவரி மாற்றக் கோரிக்கைகள்",
    "Complaints": "புகார்கள்",
    "No complaints.": "புகார்கள் இல்லை.",
    "Notifications": "அறிவிப்புகள்",
    "No notifications.": "அறிவிப்புகள் இல்லை.",
    # ---- control room
    "Total votes": "மொத்த வாக்குகள்",
    "Local votes": "உள்ளூர் வாக்குகள்",
    "Other-place (outstation) votes": "வெளியிட (வெளியூர்) வாக்குகள்",
    "RFID cards not mapped": "இணைக்கப்படாத RFID அட்டைகள்",
    "Constituency-wise and candidate-wise counts": "தொகுதி வாரியான மற்றும் வேட்பாளர் வாரியான எண்ணிக்கை",
    "WINNER": "வெற்றி",
    "No candidates.": "வேட்பாளர்கள் இல்லை.",
    "Winner:": "வெற்றியாளர்:",
    "Nothing pending.": "நிலுவையில் எதுவும் இல்லை.",
    "Approved booth slots": "அனுமதிக்கப்பட்ட வாக்குச்சாவடி நேரங்கள்",
    "No approved slots.": "அனுமதிக்கப்பட்ட நேரங்கள் இல்லை.",
    "No open complaints.": "திறந்த புகார்கள் இல்லை.",
    # ---- how to vote (note only; the page is already bilingual)
    "Watch the animation / அனிமேஷனைப் பாருங்கள்": "அனிமேஷனைப் பாருங்கள்",
}

_MONTHS = {"Jan": "ஜன.", "Feb": "பிப்.", "Mar": "மார்.", "Apr": "ஏப்.", "May": "மே", "Jun": "ஜூன்",
           "Jul": "ஜூலை", "Aug": "ஆக.", "Sep": "செப்.", "Oct": "அக்.", "Nov": "நவ.", "Dec": "டிச."}


def _month(m):
    return f"{m.group(1)} {_MONTHS[m.group(2)]} {m.group(3)}"


# Text that contains numbers / names: (regex, replacement). Applied in order.
PATTERNS = [
    (re.compile(r"Registration received\. Your Voter ID is (\S+?)\. Use it with your password to log in\."),
     r"பதிவு பெறப்பட்டது. உங்கள் வாக்காளர் ஐடி \1. கடவுச்சொல்லுடன் இதைப் பயன்படுத்தி உள்நுழையுங்கள்."),
    (re.compile(r"Registration received\. Your Voter ID is (\S+) - note it down, you need it to log in\. "
                r"The administrator will verify your documents \(18\+\), set your constituency and then map your RFID card\."),
     r"பதிவு பெறப்பட்டது. உங்கள் வாக்காளர் ஐடி \1 - இதைக் குறித்து வைத்துக்கொள்ளுங்கள், உள்நுழைய தேவை. "
     r"நிர்வாகி உங்கள் ஆவணங்களைச் (18+) சரிபார்த்து, தொகுதியை ஒதுக்கி, பின் உங்கள் RFID அட்டையை இணைப்பார்."),
    (re.compile(r"Your current booth: (.+?)\. You can choose another booth only inside your own constituency\. The administrator will approve it\."),
     r"உங்கள் தற்போதைய வாக்குச்சாவடி: \1. உங்கள் சொந்தத் தொகுதிக்குள் மட்டுமே வேறு வாக்குச்சாவடியைத் தேர்ந்தெடுக்கலாம். நிர்வாகி அனுமதிப்பார்."),
    (re.compile(r"You must be 18 or older on the election date \((\S+)\)\. You will be (\d+)\."),
     r"தேர்தல் நாளில் (\1) உங்களுக்கு 18 வயது இருக்க வேண்டும். நீங்கள் \2 வயதாக இருப்பீர்கள்."),
    (re.compile(r"Outstation requests must be made at least (\d+) days before the election \((\S+)\)\. The last day to apply was (\S+?)\."),
     r"வெளியூர் கோரிக்கைகள் தேர்தலுக்கு (\2) குறைந்தது \1 நாட்களுக்கு முன் செய்ய வேண்டும். விண்ணப்பிக்க கடைசி நாள் \3."),
    (re.compile(r"Apply at least (\d+) days before the election\. Maximum (\d+) voters from one district can be approved for each destination district\."),
     r"தேர்தலுக்கு குறைந்தது \1 நாட்களுக்கு முன் விண்ணப்பியுங்கள். ஒரு மாவட்டத்திலிருந்து ஒவ்வொரு சென்றடையும் மாவட்டத்திற்கும் அதிகபட்சம் \2 வாக்காளர்கள் அனுமதிக்கப்படுவார்கள்."),
    (re.compile(r"Login is closed\. It opens on"), "உள்நுழைவு மூடப்பட்டுள்ளது. இது திறக்கும் நாள்"),
    (re.compile(r"refreshes every (\d+) s"), r"\1 வினாடிக்கு ஒருமுறை புதுப்பிக்கப்படும்"),
    (re.compile(r"Local (\d+) · Other-place (\d+) · Turnout (\d+)% of (\d+) registered"),
     r"உள்ளூர் \1 · வெளியிடம் \2 · வாக்குப்பதிவு \3% (பதிவு பெற்றவர் \4)"),
    (re.compile(r"won by (\d+) votes?"), r"\1 வாக்கு வித்தியாசத்தில் வெற்றி"),
    (re.compile(r"Tie: no single winner"), "சமநிலை: தனி வெற்றியாளர் இல்லை"),
    (re.compile(r"No votes counted"), "வாக்குகள் எண்ணப்படவில்லை"),
    (re.compile(r"Pending outstation requests \((\d+)\)"), r"நிலுவையில் உள்ள வெளியூர் கோரிக்கைகள் (\1)"),
    (re.compile(r"Pending change requests \((\d+)\)"), r"நிலுவையில் உள்ள மாற்றக் கோரிக்கைகள் (\1)"),
    (re.compile(r"Pending voter registrations - age check \((\d+)\)"), r"நிலுவையில் உள்ள வாக்காளர் பதிவுகள் - வயது சரிபார்ப்பு (\1)"),
    (re.compile(r"Open complaints \((\d+)\)"), r"திறந்த புகார்கள் (\1)"),
    (re.compile(r"Mapped \((.+?)\)"), r"இணைக்கப்பட்டது (\1)"),
    (re.compile(r"\(current booth: (.+?)\)"), r"(தற்போதைய வாக்குச்சாவடி: \1)"),
    (re.compile(r"^not assigned$"), "ஒதுக்கப்படவில்லை"),
    (re.compile(r"(?<![\w.])(\d+) votes?\b"), r"\1 வாக்குகள்"),
    (re.compile(r"\b(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\d{4})\b"), _month),
    (re.compile(r"^No active election$"), "செயலில் உள்ள தேர்தல் இல்லை"),
]

_SKIP = re.compile(r"(<script\b.*?</script>|<style\b.*?</style>|<svg\b.*?</svg>|<!--.*?-->)", re.S | re.I)
_TAG = re.compile(r"(<[^>]+>)")
_ATTR = re.compile(r'\b(placeholder|title|aria-label|alt)="([^"]*)"')


def translate_text(text):
    """Translate one piece of visible text. Unknown text is returned unchanged."""
    plain = html.unescape(text)
    core = " ".join(plain.split())
    if not core or not re.search(r"[A-Za-z]", core):
        return text
    lead = plain[: len(plain) - len(plain.lstrip())]
    trail = plain[len(plain.rstrip()):]
    hit = DICT.get(core)
    if hit is None:
        new = core
        for rx, rep in PATTERNS:
            new = rx.sub(rep, new)
        if new == core:
            return text
        hit = new
    return html.escape(lead + hit + trail, quote=False)


def _tag(tag):
    def fix(m):
        out = translate_text(m.group(2))
        return f'{m.group(1)}="{out}"' if out != m.group(2) else m.group(0)

    return _ATTR.sub(fix, tag)


def translate_html(page):
    parts = _SKIP.split(page)
    for i in range(0, len(parts), 2):          # odd parts are the skipped script / style / svg blocks
        pieces = _TAG.split(parts[i])
        for j, piece in enumerate(pieces):
            if j % 2:                           # a tag
                pieces[j] = _tag(piece)
            else:                               # visible text
                pieces[j] = translate_text(piece)
        parts[i] = "".join(pieces)
    return "".join(parts)


class LanguageMiddleware:
    SKIP_PREFIXES = ("/admin/", "/api/", "/static/", "/media/", "/lang/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith(self.SKIP_PREFIXES):
            return response
        if not hasattr(request, "session") or request.session.get("lang") != "ta":
            return response
        if response.streaming or "text/html" not in response.get("Content-Type", ""):
            return response
        charset = response.charset or "utf-8"
        response.content = translate_html(response.content.decode(charset)).encode(charset)
        if response.has_header("Content-Length"):
            response["Content-Length"] = str(len(response.content))
        response["Content-Language"] = "ta"
        return response


def set_language(request, code):
    if code in ("en", "ta"):
        request.session["lang"] = code
    nxt = request.GET.get("next", "")
    if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        nxt = "/"
    return redirect(nxt)
