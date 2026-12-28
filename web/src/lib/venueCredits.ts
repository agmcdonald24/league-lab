// HF-1: who took each stadium photo in assets/venues/ and what lets us show it. A photo without a row here is not shown
// (lib/venues.ts), and e2e/isaf-home-field fails on a committed file without one. Never add a row from memory: open the
// source page and copy what it says.
export interface Credit {
  by: string;
  license: string; // "CC BY-SA 4.0"
  licenseUrl: string;
  source: string; // the page that states the licence
}
export const CREDITS: Record<string, Credit> = {
  ari: { by: "Gonzo fan2007", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:Packers_vs_Cardinals_2021_regular_season_game.jpg" },
  atl: { by: "Bobak Ha'Eri", license: "CC BY 3.0", licenseUrl: "https://creativecommons.org/licenses/by/3.0", source: "https://commons.wikimedia.org/wiki/File:2025-0120_CFP_NCG_Pre-Game_view_Press_Box.jpg" },
  bal: { by: "Maryland GovPics", license: "CC BY 2.0", licenseUrl: "https://creativecommons.org/licenses/by/2.0", source: "https://commons.wikimedia.org/wiki/File:Ravens_Vs_Commanders_(52318424929).jpg" },
  buf: { by: "Dekema", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:HighmarkPractice.jpg" },
  car: { by: "HangingCurve", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:BofAStadium2015.JPG" },
  chi: { by: "Ryan Dickey from Evanston, IL / Chicago, United States", license: "CC BY 2.0", licenseUrl: "https://creativecommons.org/licenses/by/2.0", source: "https://commons.wikimedia.org/wiki/File:Soldier_Field_(51762250554).jpg" },
  cin: { by: "JonRidinger", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:Paul_Brown_Stadium_interior_2017.jpg" },
  cle: { by: "Erik Drost", license: "CC BY 2.0", licenseUrl: "https://creativecommons.org/licenses/by/2.0", source: "https://commons.wikimedia.org/wiki/File:Cleveland_Browns_Stadium_(8017695594).jpg" },
  dal: { by: "Drew Tarvin from New York, United States", license: "CC BY 2.0", licenseUrl: "https://creativecommons.org/licenses/by/2.0", source: "https://commons.wikimedia.org/wiki/File:ATT_Stadium_Interior.jpg" },
  den: { by: "MhcL947", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:EmpowerFieldAtMileHigh_2026_SEA@DEN.jpg" },
  det: { by: "Ian121289S", license: "CC BY-SA 3.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/3.0", source: "https://commons.wikimedia.org/wiki/File:Ford_Field_NFL_Lions-Interior.jpg" },
  gb: { by: "Gonzo fan2007", license: "CC BY 4.0", licenseUrl: "https://creativecommons.org/licenses/by/4.0", source: "https://commons.wikimedia.org/wiki/File:Empty_Lambeau_Field_December_2026.jpg" },
  hou: { by: "User eschipul on Flickr", license: "CC BY-SA 2.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/2.0", source: "https://commons.wikimedia.org/wiki/File:Reliantstadium.jpg" },
  ind: { by: "bnpositive", license: "CC BY-SA 2.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/2.0", source: "https://commons.wikimedia.org/wiki/File:Indianapolis_Colts_host_the_Baltimore_Ravens,_Lucas_Oil_Stadium,_2008.jpg" },
  jax: { by: "Quintin Soloviev", license: "CC BY 4.0", licenseUrl: "https://creativecommons.org/licenses/by/4.0", source: "https://commons.wikimedia.org/wiki/File:EverBank_Stadium_aerial_view.jpg" },
  kc: { by: "Kj1595", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:Arrowhead_Stadium_(October_27,_2019_-_1).jpg" },
  lv: { by: "Frogis", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:2022_Las_Vegas_Bowl_Allegiant_Stadium.jpg" },
  mia: { by: "Gatorfan252525", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:Interior_of_updated_Hard_Rock_Stadium.jpg" },
  min: { by: "Myotus", license: "CC0 1.0", licenseUrl: "https://creativecommons.org/publicdomain/zero/1.0/deed.en", source: "https://commons.wikimedia.org/wiki/File:Panorama-US_Bank_Stadium_Interior.jpg" },
  ne: { by: "Art N.", license: "CC BY 2.0", licenseUrl: "https://creativecommons.org/licenses/by/2.0", source: "https://commons.wikimedia.org/wiki/File:Gillette_Stadium_(Top_View).jpg" },
  no: { by: "Glimmergloss", license: "CC0 1.0", licenseUrl: "https://creativecommons.org/publicdomain/zero/1.0/deed.en", source: "https://commons.wikimedia.org/wiki/File:Caesars_Superdome_New_Orleans,_LA.jpg" },
  nyc: { by: "All-Pro Reels from District of Columbia, USA", license: "CC BY-SA 2.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/2.0", source: "https://commons.wikimedia.org/wiki/File:DSC3658_(48824831067).jpg" },
  phi: { by: "JJonahJackalope", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:Lincoln_Financial_Field,_Philadelphia,_2024.jpg" },
  pit: { by: "Cramerwiki", license: "CC0 1.0", licenseUrl: "https://creativecommons.org/publicdomain/zero/1.0/deed.en", source: "https://commons.wikimedia.org/wiki/File:Acrisure_Stadium_2024.jpg" },
  sea: { by: "Daniel from Glasgow, United Kingdom", license: "CC BY 2.0", licenseUrl: "https://creativecommons.org/licenses/by/2.0", source: "https://commons.wikimedia.org/wiki/File:Centurylink_Field,_Seattle_(33633910734).jpg" },
  sf: { by: "Daniel Lu (User:dllu)", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:Levis_Stadium_interior_02_dllu.jpg" },
  sofi: { by: "Troutfarm27", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:SoFi_Stadium_2023.jpg" },
  tb: { by: "350z33", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:RaymondJamesStadium2022.jpg" },
  ten: { by: "Quintin Soloviev", license: "CC BY 4.0", licenseUrl: "https://creativecommons.org/licenses/by/4.0", source: "https://commons.wikimedia.org/wiki/File:Aerial_view_of_Nissan_Stadium_(Tennessee_Titans).jpg" },
  was: { by: "Dissident93", license: "CC0 1.0", licenseUrl: "https://creativecommons.org/publicdomain/zero/1.0/deed.en", source: "https://commons.wikimedia.org/wiki/File:Atlanta_Falcons_at_Washington_Commanders_2024_21.jpg" },
};
