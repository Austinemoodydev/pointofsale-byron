export const cashierStrings = {
    en: {
        language: "Language", search: "Search products", scanHelp: "Scan barcode / SKU and press Enter.",
        openShift: "Open shift", closeShift: "Close shift", shiftOpen: "Cashier shift open", shiftClosed: "Cashier shift closed",
        pay: "Pay", exactCash: "Exact cash", changeDue: "Change due", favourites: "Favourites", help: "Help", heldSales: "Held sales", receipts: "Receipts", clearSale: "Clear sale", cashReceived: "Cash received", openingFloat: "Opening float", cashSales: "Cash sales", cashRefunds: "Cash refunds", cashInOut: "Cash in / out", expectedCash: "Expected cash", shiftHistory: "Shift history",
        guideTitle: "Your first sale", guideOpen: "Open your shift to start taking sales.", guideFind: "Scan a barcode or search and add a product.",
        guidePay: "Choose a payment method and complete checkout.", guideReceipt: "Print or view the receipt to finish.", skipGuide: "Dismiss guide",
        helpScan: "Scan a product barcode, or search the catalog and select an item.", helpCash: "Enter the amount received. Change due appears below the quick cash buttons.",
        helpMpesa: "Send an STK prompt or follow the till instructions shown at checkout.", helpOffline: "Sales queue on this device while offline and sync after reconnecting.",
    },
    sw: {
        language: "Lugha", search: "Tafuta bidhaa", scanHelp: "Soma msimbo wa bidhaa au SKU kisha bonyeza Enter.",
        openShift: "Fungua zamu", closeShift: "Funga zamu", shiftOpen: "Zamu ya mhudumu imefunguliwa", shiftClosed: "Zamu imefungwa",
        pay: "Lipa", exactCash: "Pesa kamili", changeDue: "Chenji", favourites: "Vipendwa", help: "Msaada", heldSales: "Mauzo yaliyohifadhiwa", receipts: "Risiti", clearSale: "Futa mauzo", cashReceived: "Pesa zilizopokelewa", openingFloat: "Salio la kuanzia", cashSales: "Mauzo ya pesa", cashRefunds: "Marejesho ya pesa", cashInOut: "Pesa ndani / nje", expectedCash: "Pesa zinazotarajiwa", shiftHistory: "Historia ya zamu",
        guideTitle: "Mauzo yako ya kwanza", guideOpen: "Fungua zamu ili kuanza kupokea mauzo.", guideFind: "Soma msimbo au tafuta bidhaa na uiongeze.",
        guidePay: "Chagua njia ya malipo kisha kamilisha malipo.", guideReceipt: "Chapisha au tazama risiti ili umalize.", skipGuide: "Funga mwongozo",
        helpScan: "Soma msimbo wa bidhaa au tafuta kwenye orodha kisha uchague bidhaa.", helpCash: "Weka pesa ulizopokea. Chenji itaonekana chini ya vitufe vya pesa.",
        helpMpesa: "Tuma ombi la STK au fuata maelekezo ya till yanayoonyeshwa wakati wa malipo.", helpOffline: "Mauzo huhifadhiwa kwenye kifaa ukiwa nje ya mtandao na kusawazishwa ukirejea.",
    },
} as const;

export type CashierLanguage = keyof typeof cashierStrings;
