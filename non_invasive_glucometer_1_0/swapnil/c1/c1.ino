// include the library code:
#include <LiquidCrystal.h>

// initialize the library by associating any needed LCD interface pin
// with the arduino pin number it is connected to
int contrast=6;

double vals[9];

double sensorValue, g, v;

const int rs = 12, en = 11, d4 = 5, d5 = 4, d6 = 3, d7 = 2;
LiquidCrystal lcd(rs, en, d4, d5, d6, d7);

void setup() {
  Serial.begin(9600);
  analogWrite(6, contrast);

  // set up the LCD's number of columns and rows:
  lcd.begin(16, 2);
  lcd.setCursor(0,0);
  lcd.print("GlucoQ");
  delay(1500);

  Serial.print("GlucoQ");
  lcd.clear();
  lcd.print("Insert finger:");
  delay(5000);
  lcd.clear();

  Serial.println(" Insert finger:");



  // Print a message to the LCD.
}

void loop() {
  // set the cursor to column 0, line 1
  // (note: line 1 is the second row, since counting begins with 0):
  
  lcd.print("Calculating...");

  Serial.println("Calculating...");
  
  

  for(int i=0; i<10;i++){
     double sensorValue = analogRead(A5);
     double v =((sensorValue*5)/1024);
     double g = (309.53*v)-403.49;
     //Serial.println(g);
     vals[i] = g;
     delay(1000);
  
  }
 int sum = 0;

 for (int j=0;j<10;j++){
   
   sum += vals[j];
 }

 lcd.clear();
 float avg = sum/10;
 round(avg);
 //avg=int(avg)




  
  
  lcd.print(avg);
  lcd.print(" mg/dl");
  delay(10000);
  lcd.clear();
  Serial.println(avg);
  delay(1000);
  lcd.print("Reset Device!");
  delay(10000);
  lcd.clear();
  lcd.setCursor(0, 1);

}


