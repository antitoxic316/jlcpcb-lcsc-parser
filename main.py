import pandas as pd
import re
import traceback
import time
import math

from bs4 import BeautifulSoup
import requests

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException, TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions

#TODO:make generic unit conversion functionality
#TODO:implement approximate values
#TODO:implement parsing pinheaders other size then 2.54
#TODO:implement parsing direction of pinheaders

FILE_PATH = "game-console.csv"
OUT_FILE = "o.csv"

BASE_IC_SEARCH_URL = r"https://jlcpcb.com/parts/componentSearch?searchTxt="

IMPL_WAIT = 5
EXPL_WAIT = 5
PAUSE_TIME = 5
SMALL_PAUSE_TIME = 1

supported_smt_sizes = ["0805", "1206", "1812"] 

annotations = {
    'p': -12,
    'n': -9,
    'u': -6,
    'µ': -6,
    'μ': -6,
    'm': -3,
    'k': 3,
    'K': 3,
    'M': 6
}

# regex filters IC names from values of capacitors, resistors etc
#102F matched
#CP2102N not matched
#102 matched
#1.20pF matched
#10K matched
def filter_scientific_values(val: str) -> bool:
    pattern = re.compile(r"^(?:\d+\.\d+|\d+)(?:.{0,2})?$") 
    return pattern.match(val);

def parse_connector_pin_dims(footprint: str) -> str: # 2x6P
    pins = re.findall(r"0*(\d+)x0*(\d+)", footprint)

    print(pins)
    if len(pins[0]) != 2:
        return None

    res = pins[0][0] + 'x' + pins[0][1] + 'P' 
    return res

#input should only be number like 4.7u without component designators
def convert_val_to_pico(val: str) -> float:
    if val[-1].isdigit():
        #assumed without multiplier
        return math.pow(10, annotations['p'] * -1) * float(val)
    
    if not annotations[val[-1]]:
        print("no annotation {}".format(val[-1]))
        raise ValueError

    val_in_pico = math.pow(10, annotations[val[-1]] - annotations['p']) * float(val[:-1])
    print(val_in_pico)
    return val_in_pico

#input should only be number like 4.7u without component designators
def convert_val_to_micro(val: str) -> float:
    if val[-1].isdigit():
        #assumed without multiplier
        return math.pow(10, annotations['u'] * -1) * float(val)
    
    if not annotations[val[-1]]:
        print("no annotation {}".format(val[-1]))
        raise ValueError

    val_in_micro = math.pow(10, annotations[val[-1]] - annotations['u']) * float(val[:-1])
    print(val_in_micro)
    return val_in_micro

#input should only be number like 10K without component designators
def convert_val_to_natural(val: str) -> float:
    if val[-1].isdigit():
        #assumed without multiplier
        return float(val)
    
    if not annotations[val[-1]]:
        print("no annotation {}".format(val[-1]))
        raise ValueError

    print(val[-1])
    print(annotations[val[-1]])
    val_in_natural = math.pow(10, annotations[val[-1]]) * float(val[:-1])
    print(val_in_natural)
    return val_in_natural

#input should only be number like 4.7u without component designators
def reduce_unit(val: str) -> str:
    if val[-1].isdigit():
        #assumed without multiplier
        return None

    if not annotations[val[-1]]:
        print("no annotation {}".format(val[-1]))
        raise ValueError

    keys = list(annotations)  
    current_i = keys.index(val[-1])
    while current_i > -1:
        prev_annotation = keys[current_i-1]
        next_val = annotations[prev_annotation]
        if next_val == annotations[keys[current_i]]:
            print(annotations[keys[current_i]])
            current_i -= 1
        else:
            break
    if not prev_annotation or current_i == -1:
        print("no lesser annotation then {}".format(val[-1]))
        raise ValueError

    val_in_pico = math.pow(10, annotations[val[-1]] - annotations[prev_annotation]) * float(val[:-1])
    str_num = str(val_in_pico)
    str_num = str_num.replace(".0", "", 1)
    str_num += prev_annotation
    return str_num


def value_approaches_enough(a: str, b: str, tolerance: float) -> bool:
    return True

def parse_LCSC_from_href(href: str):
    if not href: return None

    spl = href.split('/')
    print(spl)
    return spl[-1]

def driver_get_first_table_elem_link(driver) -> str:
    try:
        ignored_exceptions=(StaleElementReferenceException, NoSuchElementException)
        detail_href = WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                            .until(expected_conditions.presence_of_element_located((By.XPATH, "//table//tbody//tr//td//div//div//div//div//a")))\
                            .get_attribute("href")
        return detail_href
    except TimeoutException as e:
        print(e)
        return None

def driver_init():
    options = Options()
    #options.add_argument("--headless")
    driver = webdriver.Chrome(options=options)
    driver.maximize_window()
    driver.implicitly_wait(IMPL_WAIT)
    return driver


def parse_LCSC_for_IC(name: str ) -> str:
    print("parsing IC {}".format(name))
    

    driver = driver_init()
    driver.get("https://jlcpcb.com/parts")

    text_box = driver.find_element(by=By.CSS_SELECTOR, value="input.el-input__inner[placeholder='Search by Part # / Keyword']")
    text_box.send_keys(name)
    text_box.send_keys(Keys.ENTER)

    href = driver_get_first_table_elem_link(driver)

    print(href)
    
    driver.quit()
    return href

#value_margin from 0 to 100%
def parse_LCSC_for_cap(label: str, footprint: str, value_margin = 0) -> str:
    print("{} parsing cap".format(label))
    driver = driver_init()
    driver.get("https://jlcpcb.com/parts/in-stock-parts")

    ignored_exceptions=(StaleElementReferenceException,)
    WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                        .until(expected_conditions.element_to_be_clickable(
                            (By.XPATH, "//div[normalize-space()='Capacitors']"))
                        ).click()

    time.sleep(PAUSE_TIME) #pause needed to not overload js
    
    for size in supported_smt_sizes:
        if size in footprint:
            print(size)
            WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                        .until(expected_conditions.presence_of_element_located(
                            (By.XPATH, "//div[normalize-space()='PackageType']/following-sibling::div//div//div//input"))
                        ).send_keys(size)
            try:
                WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                            .until(expected_conditions.element_to_be_clickable(
                                (By.XPATH, "//div[normalize-space()='{}']".format(size)))
                            ).click()
            except TimeoutException:
                print("failed to locate capacitor {} with size {}".format(footprint, size))
                driver.quit()
                return
            break

    #by default jlcpcb sets capacitance filters to pico farads
    #the label variable for cap is 4.7uF so we pass 4.7u to converter
    cap_val_in_pF = convert_val_to_pico(label[:-1]) 

    if label[0] == '0':
        label = reduce_unit(label[:-1]) + 'F'
    label = label.replace("μ", "u", 1) #for jlcpcb filter convention
    print(label)

    WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                .until(expected_conditions.presence_of_element_located(
                    (By.XPATH, "//div[normalize-space()='Capacitance']/following-sibling::div//div//div//input"))
                ).send_keys(str(cap_val_in_pF))
    try:
        WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                    .until(expected_conditions.element_to_be_clickable(
                        (By.XPATH, "//div[normalize-space()='{}']".format(label)))
                    ).click()
    except TimeoutException:
        print("failed to locate capacitor {} with value {}".format(footprint, label))
        driver.quit()
        return

    try:
        time.sleep(PAUSE_TIME)
        WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                        .until(expected_conditions.element_to_be_clickable((By.XPATH, "//div//div//button//span[normalize-space()='Apply']")))\
                        .click()
        time.sleep(PAUSE_TIME)
    except Exception as e:
        print(e)

    href = driver_get_first_table_elem_link(driver)
    
    driver.quit()
    
    return href


def parse_LCSC_for_resistor(label: str, footprint: str, value_margin = 0.1) -> str:
    print("{} parsing resistor".format(label))
    driver = driver_init()
    driver.get("https://jlcpcb.com/parts/2nd/Resistors/Chip_Resistor_Surface_Mount_2980")

    ignored_exceptions=(StaleElementReferenceException,)

    for size in supported_smt_sizes:
        if size in footprint:
            print(size)
            WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                        .until(expected_conditions.presence_of_element_located(
                            (By.XPATH, "//div[normalize-space()='PackageType']/following-sibling::div//div//div//input"))
                        ).send_keys(size)
            try:
                WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                            .until(expected_conditions.element_to_be_clickable(
                                (By.XPATH, "//div[normalize-space()='{}']".format(size)))
                            ).click()
            except TimeoutException:
                print("failed to locate inductor {} with size {}".format(footprint, size))
                driver.quit()
                return
            break
    

    if label[-1] != 'Ω':
        res_val_in_natural = convert_val_to_natural(label) 

        label = label + 'Ω'
        label = label.replace("K", "k", 1) #for jlcpcb filter convention
        print(label)
    else:
        print("unsupported format {}".format(label))

    WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                .until(expected_conditions.presence_of_element_located(
                    (By.XPATH, "//div[normalize-space()='Resistance']/following-sibling::div//div//div//input"))
                ).send_keys(str(res_val_in_natural))
    try:
        WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                    .until(expected_conditions.element_to_be_clickable(
                        (By.XPATH, "//div[normalize-space()='{}']".format(label)))
                    ).click()
    except TimeoutException:
        try:
            approx_val = WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                    .until(expected_conditions.element_to_be_clickable(
                        (By.XPATH, "//li//div[normalize-space()='Resistance']/following-sibling::div//div//div//ul//li//div"))
                    ).get_attribute("title")

            if value_approaches_enough(approx_val, label, tolerance=value_margin):
                WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                    .until(expected_conditions.element_to_be_clickable(
                        (By.XPATH, "//li//div[normalize-space()='Resistance']/following-sibling::div//div//div//ul//li//div"))
                    ).click()
        except TimeoutException:
            print("failed to locate resistor {} with value {}".format(footprint, label))
            driver.quit()
            return

    try:
        time.sleep(PAUSE_TIME)
        WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                        .until(expected_conditions.element_to_be_clickable((By.XPATH, "//div//div//button//span[normalize-space()='Apply']")))\
                        .click()
        time.sleep(SMALL_PAUSE_TIME)
    except Exception as e:
        print(e)

    href = driver_get_first_table_elem_link(driver)
    driver.quit()
    return href

def parse_LCSC_for_inductor(label: str, footprint: str) -> str:
    print("{} parsing inductor".format(label))
    driver = driver_init()
    driver.get("https://jlcpcb.com/parts/2nd/Inductors_Coils_Chokes/Inductors_(SMD)_2936")

    ignored_exceptions=(StaleElementReferenceException,)

    size_parsed = False
    for size in supported_smt_sizes:
        if size in footprint:
            print(size)
            WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                        .until(expected_conditions.presence_of_element_located(
                            (By.XPATH, "//div[normalize-space()='PackageType']/following-sibling::div//div//div//input"))
                        ).send_keys(size)
            try:
                WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                            .until(expected_conditions.element_to_be_clickable(
                                (By.XPATH, "//div[normalize-space()='{}']".format(size)))
                            ).click()
            
                size_parsed = True
            except TimeoutException:
                print("failed to locate inductor {} with size {}".format(footprint, size))
                driver.quit()
                return
            break

    if not size_parsed:
        print("failed to parse size for cap {} from footprint {}".format(label, footprint))
    
    #by default jlcpcb sets inductance filters to micro henry
    #the label variable for ind is 4.7uH so we pass 4.7u to converter
    ind_val_in_uH = convert_val_to_micro(label[:-1]) 

    if label[0] == '0':
        label = reduce_unit(label[:-1]) + 'H'
    label = label.replace("μ", "u", 1) #for jlcpcb filter convention
    print(label)

    WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                .until(expected_conditions.presence_of_element_located(
                    (By.XPATH, "//div[normalize-space()='Inductance']/following-sibling::div//div//div//input"))
                ).send_keys(str(ind_val_in_uH))
    try:
        WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                    .until(expected_conditions.element_to_be_clickable(
                        (By.XPATH, "//div[normalize-space()='{}']".format(label)))
                    ).click()
    except TimeoutException:
        print("failed to locate inductor {} with value {}".format(footprint, label))
        driver.quit()
        return

    try:
        time.sleep(PAUSE_TIME)
        WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                        .until(expected_conditions.element_to_be_clickable((By.XPATH, "//div//div//button//span[normalize-space()='Apply']")))\
                        .click()
        time.sleep(PAUSE_TIME*2) # slow js
    except Exception as e:
        print(e)

    href = driver_get_first_table_elem_link(driver)
    driver.quit()
    return href


def parse_LCSC_for_pinheader(footprint: str) -> str:
    print("{} parsing connector".format(footprint))
    driver = driver_init()
    driver.get("https://jlcpcb.com/parts/2nd/Connectors/Pin_Headers_3127")

    ignored_exceptions=(StaleElementReferenceException,)

    WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                .until(expected_conditions.element_to_be_clickable(
                    (By.XPATH, "//div//span[normalize-space()='Scrolling']"))
                ).click()

    time.sleep(SMALL_PAUSE_TIME)
    WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                            .until(expected_conditions.element_to_be_clickable(
                                (By.XPATH, "//div[normalize-space()='Pin Header']"))
                            ).click()
    
    time.sleep(SMALL_PAUSE_TIME)
    WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                .until(expected_conditions.element_to_be_clickable(
                    (By.XPATH, "//li//div[normalize-space()='Row Spacing']/following-sibling::div//div//div//ul//li//div[normalize-space()='2.54mm']"))
                ).click()
    
    WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                .until(expected_conditions.element_to_be_clickable(
                    (By.XPATH, "//li//div[normalize-space()='Pitch']/following-sibling::div//div//div//ul//li//div[normalize-space()='2.54mm']"))
                ).click()

    pins_str = parse_connector_pin_dims(footprint)
    if not pins_str: raise ValueError(footprint)
    
    time.sleep(SMALL_PAUSE_TIME)
    WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                .until(expected_conditions.element_to_be_clickable(
                    (By.XPATH, "//div[normalize-space()='Pin Structure']/following-sibling::div//div//div//input"))
                ).send_keys(str(pins_str))
    try:
        WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                    .until(expected_conditions.element_to_be_clickable(
                        (By.XPATH, "//div[normalize-space()='{}']".format(pins_str)))
                    ).click()
    except TimeoutException:
        print("failed to locate pinheader {} with structure {}".format(footprint, pins_str))
        driver.quit()
        return

    time.sleep(SMALL_PAUSE_TIME)

    try:
        WebDriverWait(driver, EXPL_WAIT,ignored_exceptions=ignored_exceptions)\
                        .until(expected_conditions.element_to_be_clickable((By.XPATH, "//div//div//button//span[normalize-space()='Apply']")))\
                        .click()
        time.sleep(SMALL_PAUSE_TIME)
    except Exception as e:
        print(e)

    href = driver_get_first_table_elem_link(driver)
    driver.quit()
    return href

def mk_row(href: str, orig_row: pd.Series) -> dict:
    lcsc = parse_LCSC_from_href(href)
    row = {
        "Comment": orig_row["Comment"],
        "Designator": orig_row["Designator"],
        "Footprint": orig_row["Footprint"],
        "LCSC": lcsc,
        "URL": href
    }

    return row

def parse_LCSC(csv_df: pd.DataFrame):
    col = pd.DataFrame(None);
    new_rows = []

    print(parse_LCSC_for_cap("10μF", "Capacitor_SMD:C_0805_2012Metric_Pad1.18x1.45mm_HandSolder"))

    for _, row in csv.iterrows():
        label = row["Comment"]
        footprint = row["Footprint"]
        print(footprint)
        if ":C_" in footprint:
            href = parse_LCSC_for_cap(label, footprint)
            new_rows.append(mk_row(href, row))
            continue

        if ":R_" in footprint:
            href = parse_LCSC_for_resistor(label, footprint)
            new_rows.append(mk_row(href, row))
            continue


        if ":L_" in footprint:
            href = parse_LCSC_for_inductor(label, footprint)
            new_rows.append(mk_row(href, row))
            continue

        if ":PinHeader_" in footprint:
            href = parse_LCSC_for_pinheader(footprint)
            new_rows.append(mk_row(href, row))
            continue

        val_attempt = filter_scientific_values(label)
        if not val_attempt:
            href = parse_LCSC_for_IC(label)
            new_rows.append(mk_row(href, row))
            continue

    new_csv = pd.DataFrame(new_rows)
    new_csv.to_csv(OUT_FILE, index=False)
        

if __name__ == "__main__":
    csv = pd.read_csv(FILE_PATH)
    parse_LCSC(csv)
