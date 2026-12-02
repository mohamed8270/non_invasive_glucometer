
#include <SoftwareSerial.h>

SoftwareSerial mySerial(2,3);
#include <LiquidCrystal.h>
#define USE_ARDUINO_INTERRUPTS true    // Set-up low-level interrupts for most acurate BPM math.
#include <PulseSensorPlayground.h>     // Includes the PulseSensorPlayground Library.   
LiquidCrystal lcd(13, 12, 11, 10, 9, 8);
//  Variables
const int PulseWire = A1;       // PulseSensor PURPLE WIRE connected to ANALOG PIN 0
const int LED13 = A3;          // The on-board Arduino LED, close to PIN 13.
int Threshold = 550;           // Determine which Signal to "count as a beat" and which to ignore.
                               // Use the "Gettting Started Project" to fine-tune Threshold Value beyond default setting.
                               // Otherwise leave the default "550" value. 
                               
PulseSensorPlayground pulseSensor;  // Creates an instance of the PulseSensorPlayground object called "pulseSensor"


void setup() {   
  mySerial.begin(9600);
  Serial.begin(9600);          // For Serial Monitor
  lcd.begin(16, 2);
  // Configure the PulseSensor object, by assigning our variables to it. 
  pulseSensor.analogInput(PulseWire);   
  pulseSensor.blinkOnPulse(LED13);       //auto-magically blink Arduino's LED with heartbeat.
  pulseSensor.setThreshold(Threshold);   

  // Double-check the "pulseSensor" object was created and "began" seeing a signal. 
   if (pulseSensor.begin()) {
    //Serial.println("We created a pulseSensor Object !");  //This prints one time at Arduino power-up,  or on Arduino reset.  
  }
}



void loop() {


 float i = analogRead(A0);
  lcd.setCursor(0,0);
    lcd.print("NC=");
  lcd.print(i);
  
  

float GL = pulseSensor.getBeatsPerMinute();  
if (pulseSensor.sawStartOfBeat()) {            // Constantly test to see if "a beat happened". 
    lcd.setCursor(0,1);
    lcd.print("GL: ");                        // Print phrase "BPM: " 
 lcd.print(GL);                     // Print the value inside of myBPM. 
 
}



Serial.print(i);
Serial.print("  ");           
Serial.println(GL);   


Serial.print(";");
Serial.print(i);
mySerial.print(":");                        // Print phrase "BPM: " 
mySerial.print(i);
mySerial.print(":");                        // Print phrase "BPM: " 
mySerial.println(GL);
delay(2000);                    // considered best practice in a simple sketch.

}


  
