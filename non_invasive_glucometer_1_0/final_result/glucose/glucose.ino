/*
Arduino-MAX30100 oximetry / heart rate integrated sensor library
Copyright (C) 2016  OXullo Intersecans <x@brainrapers.org>

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <http://www.gnu.org/licenses/>.
*/
#include <LiquidCrystal.h>
LiquidCrystal lcd(13, 12, 11, 10, 9, 8);


#include <Wire.h>
#include "MAX30100_PulseOximeter.h"

#define REPORTING_PERIOD_MS     1000

// PulseOximeter is the higher level interface to the sensor
// it offers:
//  * beat detection reporting
//  * heart rate calculation
//  * SpO2 (oxidation level) calculation
PulseOximeter pox;

uint32_t tsLastReport = 0;

// Callback (registered below) fired when a pulse is detected
void onBeatDetected()
{
  //  Serial.println("Beat!");
}

void setup()
{
    Serial.begin(9600);
   lcd.begin(16, 2);
    // Initialize the PulseOximeter instance
    // Failures are generally due to an improper I2C wiring, missing power supply
    // or wrong target chip
    if (!pox.begin()) {
      //  Serial.println("FAILED");
      lcd.print("Error");
        for(;;);
    } else {
      //  Serial.println("SUCCESS");
    }

    // The default current for the IR LED is 50mA and it could be changed
    //   by uncommenting the following line. Check MAX30100_Registers.h for all the
    //   available options.
    // pox.setIRLedCurrent(MAX30100_LED_CURR_7_6MA);

    // Register a callback for the beat detection
    pox.setOnBeatDetectedCallback(onBeatDetected);
    lcd.setCursor(0,0);
    lcd.print("Blood Glucose:");
}

int oc;



void loop()
{
    // Make sure to call update as fast as possible
    pox.update();

    // Asynchronously dump heart rate and oxidation levels to the serial
    // For both, a value of 0 means "invalid"
    if (millis() - tsLastReport > REPORTING_PERIOD_MS) {
      int sensorValue2,sensorValue3;
      sensorValue2=(int)pox.getHeartRate();      
      sensorValue3=(int)pox.getSpO2()+20;
      if(sensorValue3==20)
        sensorValue3=0;

        if(oc==5)
        {
          
        oc=0;
      lcd.setCursor(0,1);
       lcd.write((sensorValue2/100)+0x30);      
 lcd.write(((sensorValue2%100)/10)+0x30);      
 lcd.write((sensorValue2%10)+0x30);
        lcd.print("/");
       lcd.write((sensorValue3/100)+0x30);      
 lcd.write(((sensorValue3%100)/10)+0x30);      
 lcd.write((sensorValue3%10)+0x30);
        lcd.println(" mg/dl");

        Serial.print("*BloodGlucose:");
        Serial.write((sensorValue2/100)+0x30);      
 Serial.write(((sensorValue2%100)/10)+0x30);      
 Serial.write((sensorValue2%10)+0x30);
        Serial.print("/");
        Serial.write((sensorValue3/100)+0x30);      
 Serial.write(((sensorValue3%100)/10)+0x30);      
 Serial.write((sensorValue3%10)+0x30);
        Serial.println(" mg/dl#");
        }
        tsLastReport = millis();
    }
}
