#import "template.typ": capped_image, publication, video_warning

#show: publication.with(
  title: "Three Doors Open",
  headline: [Three Doors Open],
  subtitle: [How an Extra Bus Door can Save Time and Money],
  phase: "",
  dateline: "December 17, 2026",
  contributors: ("John Ericson", "Darius Jankauskas", "Thor Kargatis", [#link("https://www.etany.org/about-us#:~:text=Alon%20Levy")[Alon Levy]], [#link("https://www.etany.org/about-us#:~:text=Blair%20Lorenzo")[Blair Lorenzo]], [#link("https://www.etany.org/about-us#:~:text=Khyber%20Sen")[Khyber Sen]], ),
  contributors_note: "We wish to acknowledge the following ETA members who contributed to this report, and without whose hard work it would not be possible:",
  warnings: (
    [the image #raw("52579353189_4baca20653_b") has asset lines after its caption or credit; move them above both],
    [the image #raw("Interior_of_a_Peter_Witt_streetcar_of_the_TTC,_showing_the_pay_upon_exit_system") has asset lines after its caption or credit; move them above both],
    [the image #raw("labeled-single-channel-door-aa8cb073") has asset lines after its caption or credit; move them above both],
    [the image #raw("labeled-double-channel-door") has asset lines after its caption or credit; move them above both],
    [the image #raw("Solaris-video-frame-mt-pleasant-jul21") has asset lines after its caption or credit; move them above both],
    [the image #raw("Solaris_trolly_bus_20260722_Web_021") has asset lines after its caption or credit; move them above both],
    [the image #raw("Solaris_trolly_bus_20260722_Web_012") has asset lines after its caption or credit; move them above both],
    [14 suggestions still open on this tab; the build publishes the document without them, as it reads today],
    [2 comment threads still open on this tab],
  ),
  hero: [
#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/three-doors-open/#/media/File:52579353189_4baca20653_b.jpg")[#capped_image("print/52579353189_4baca20653_b.jpg", alt: "A third door, like the one on this bus in Singapore, can speed service and improve passenger flow.")],
  caption: [A third door, like the one on this bus in Singapore, can speed service and improve passenger flow. \
  #link("https://www.flickr.com/photos/theisbman/52579353189/")[Credit: Ryan Ch’ng]#super[#link(<src1>)[\[1\]]]],
)
  ],
)

= Stuck Waiting

Almost everyone who has ridden a busy bus route in the United States or Canada has had the unpleasant experience of needing to wait in a long line to board a bus.
Waiting behind a long line of people as they are forced through a single door to pay their fare not only is a frustrating experience but also slows service dramatically.
Some agencies make things easier by adopting all-door boarding, where passengers can board at any door, such as on the MTA’s Select Bus Service (SBS).
Even then, however, crowding can make getting on or off a busy bus a slow and stressful struggle, again impairing service.

There is one potential solution to these problems that is rarely used in the US: adding a third door—or, in the case of articulated “bendy” buses, a fourth door.
Three- and four-door buses are common in Europe, and are commonly used in bus rapid transit (BRT) systems in Asia and Latin America (some cities even have bi-articulated buses with six doors).
They improve passenger circulation, reduce dwell time, and make transit faster to ride and easier to use.
Three-door buses are a proven technology with tangible benefits for North American transit agencies.
In fact, in New York City alone, three-door buses could provide up to \$255 million in passenger time savings every year.
Their lack of adoption here not only speaks to issues facing bus procurement, but also presents a potentially easy opportunity to improve service.

= An Extra Door

Transit planners in the United States and Canada have standardized on a common practice for bus procurement and boarding over the last century.
Passengers enter through the front door, pay at a farebox by the driver, and once they reach their destination, exit through a second door around two-thirds of the way down the bus.
This system dates all the way back to the standardized PCC streetcars of the 1930s, having evolved out of an earlier design, the so-called “Peter Witt” streetcar, where passengers entered freely through a front door and paid a separate conductor, either when exiting through a middle door or to sit in the rear of the car.
The modern design allowed buses to be run with a single operator, reducing costs and informing the vehicle design and procurement practices of North American transit agencies ever since.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/three-doors-open/#/media/File:Interior_of_a_Peter_Witt_streetcar_of_the_TTC%2C_showing_the_pay_upon_exit_system.jpg")[#capped_image("print/Interior_of_a_Peter_Witt_streetcar_of_the_TTC,_showing_the_pay_upon_exit_system.jpg", alt: "The interior of a Peter Witt streetcar in Toronto, showing the “pay as you pass” the conductor fare collection system.")],
  caption: [The interior of a Peter Witt streetcar in Toronto, showing the “pay as you pass” the conductor fare collection system. \
  #link("https://commons.wikimedia.org/wiki/File:Interior_of_a_Peter_Witt_streetcar_of_the_TTC,_showing_the_pay_upon_exit_system.jpg")[Credit: Alfred Pearson, City of Toronto Archives]#super[#link(<src2>)[\[2\]]]],
)

Unfortunately, this creates another problem: long lines at busy stops as riders wait to pay their fares.
Many transit agencies have improved this by allowing all-door boarding, where riders can enter through any door by tapping to pay as they enter, carrying a pre-paid pass, or paying off-board the vehicle. #link("https://escholarship.org/uc/item/4jq618k5")[All-door boarding can dramatically reduce the amount of time buses spend at stops]#super[#link(<src3>)[\[3\]]], which is a major reason that the #link("https://www.governor.ny.gov/news/governor-hochul-and-mayor-mamdani-unveil-historic-plan-build-fastest-best-bus-system-new-york")[MTA has promised to ]#super[#link(<src4>)[\[4\]]]implement the practice in 2027.
But once all-door boarding is in place, the performance of buses becomes limited by the vehicles themselves.
All standard-length buses on sale in the United States today have the same two doors they have always had.

Elsewhere around the world, however, transit agencies and bus manufacturers have adopted a straightforward solution: add more doors.
Large cities in Europe, Asia, and Latin America often have three-door standard-length (40 ft/12 m) buses and four-door articulated (60 ft/18 m) buses serving busy routes.
By adding a door at the very back of the bus, behind the rear axle, these vehicles improve passenger circulation.
Passengers in the rear no longer have to fight their way forward past boarding passengers to get off of a bus.
In addition, while most North American buses have raised areas in the rear, most European manufacturers keep the floor low throughout the entire length of the vehicle, making it more likely that riders will move to the rear.
This better uses the entire space available and increases capacity while reducing dwells.
More doors also allow boarding passengers to choose to use less busy doors.

The rest of this report investigates just how valuable this extra door would be, interrogating:

- How much of an impact three- and four-door buses have on dwell time.
- How much this extra door costs.
- How the US regulatory environment has prevented low-cost three- and four-door buses from being sold in the US.

In short, three-door buses save time and money while improving the rider experience and bringing North American procurement in line with international best practices.

= Dwell Times

The primary advantage of three- and four-door buses is that they decrease dwell time—that is, the amount of time the bus is stopped discharging and picking up riders.

The #link("https://www.nationalacademies.org/read/29449/chapter/7")[Transit Capacity and Quality of Service Manual]#super[#link(<src5>)[\[5\]]] (TCQSM), 4th edition, gives the following #link("https://www.nationalacademies.org/read/29449/chapter/7#320")[boarding and alighting times per door channel]#super[#link(<src6>)[\[6\]]]:

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/three-doors-open/#/media/File:Passenger_Times_for_Single_Door_Channel.svg")[#capped_image("print/Passenger_Times_for_Single_Door_Channel.svg", alt: "Passenger Times for Single Door Channel: Bar chart of Seconds per Passenger per Channel for each Passenger Action.")],
)

#figure(
  table(
    columns: 2,
    align: start,
    [#strong[Passenger Action]],
    [#strong[Seconds per Passenger per Channel]],
    [Boarding with offboard or no fare payment],
    [1.75],
    [Boarding with onboard contactless payment],
    [2.75],
    [Alighting (front door)],
    [2.5],
    [Alighting (center/rear door)],
    [1.75],
  ),
  caption: figure.caption(position: top)[Passenger Times for Single Door Channel],
  kind: "chart-data",
  supplement: none,
  numbering: none,
)

Bus doors are usually analyzed by the number of channels, that is, individual paths wide enough for a single person to board or alight.
Doors have one or two channels, depending on whether they are wide enough for two passengers to get on or off simultaneously.
A single-channel door is typically less than 1 m wide, whereas a double-channel door is 1–1.6 m wide.
Buses in the North American market almost universally have single-channel front doors while their other doors vary.
European buses used on urban routes typically have double-channel doors at all locations.

All of the above numbers increase by 0.5 s per passenger if the bus is more crowded than the norm,#footnote[#link("https://www.nationalacademies.org/read/29449/chapter/7#320")[Defined]#super[#link(<src6>)[\[6\]]] as 140% of seating capacity for most transit buses, or when standing area is less than 3.2 ft#super[2] per passenger on buses with high density seating layouts (full longitudinal seating).] by another 0.5 s per passenger if the bus has step entry, and by 20% if more than 25% of passengers flow in the opposite direction to the majority.
Moreover, passengers don’t distribute themselves perfectly equally across all doors and channels:

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/three-doors-open/#/media/File:Passengers_per_Busiest_Door_Channel.svg")[#capped_image("print/Passengers_per_Busiest_Door_Channel.svg", alt: "Passengers per Busiest Door Channel: Line chart of Proportion of passengers through busiest door channel (Boarding and Alighting) by Door Channels.")],
  caption: [Credit: ETA],
)
#label("Passengers_per_Busiest_Door_Channel")

#figure(
  table(
    columns: 3,
    align: start,
    table.cell(rowspan: 2)[Door Channels],
    table.cell(colspan: 2)[Proportion of passengers through busiest door channel],
    [Boarding],
    [Alighting],
    [2],
    [60%],
    [75%],
    [3],
    [45%],
    [45%],
    [4],
    [35%],
    [35%],
    [6],
    [25%],
    [25%],
  ),
  caption: figure.caption(position: top)[#link("https://www.nationalacademies.org/read/29449/chapter/7#388")[Passengers per Busiest Door Channel]#super[#link(<src7>)[\[7\]]]],
  kind: "chart-data",
  supplement: none,
  numbering: none,
)

Under the status quo, vehicles have two or three channels available per standard-length bus (a narrow front door and a narrow or wide rear door) and usually three per articulated bus (either three single-channel doors or a single rear double-channel door).
With standard buses with three wide doors and articulated buses with four wide doors, this would rise to six and eight channels, respectively.
With eight channels, the TCQSM 4th edition has no precise figures since such vehicles do not exist in the North American market, but a table from the #link("https://onlinepubs.trb.org/onlinepubs/tcrp/tcrp_webdoc_6-a.pdf#[0,{%22name%22:%22FitH%22},795]")[1st edition]#super[#link(<src8>)[\[8\]]] suggests 0.3 seconds per passenger in boarding time if there is no on-board fare collection.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/three-doors-open/#/media/File:labeled-single-channel-door-aa8cb073.jpg")[#capped_image("print/labeled-single-channel-door-aa8cb073.jpg", alt: "A 34 in-wide, single-channel door on an ENC Axess bus at Rutgers University.")],
  caption: [A 34 in-wide,#footnote[Measured as the distance between the handholds on the doors as the usable width, not the width of the doorframe itself.]<footnote:2> single-channel door on an ENC Axess bus at Rutgers University. \
  Credit: ETA (Thor Kargatis)],
)

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/three-doors-open/#/media/File:labeled-double-channel-door.jpg")[#capped_image("print/labeled-double-channel-door.jpg", alt: "A 41 in-wide, double-channel door on an ENC Axess bus at Rutgers University.")],
  caption: [A 41 in-wide,#footnote(<footnote:2>) double-channel door on an ENC Axess bus at Rutgers University. \
  Credit: ETA (Thor Kargatis)],
)

We can compute estimates for total boarding and alighting time from the two TCQSM tables above, based on the number of door channels and type of fare collection.
There are two possible regimes for this, depending on how the bus is used.
In one regime, there are, in common practice, boarding-only stops and alighting-only stops: for example, the so-called #link("https://www.mta.info/document/160201#page=15")[rush routes]#super[#link(<src9>)[\[9\]]] in the Queens bus redesign, connecting outlying areas with subway stations.
In the other regime, the bus is more mixed and an individual stop may be used for a mix of boarding and alighting.
These produce somewhat separate numbers:

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/three-doors-open/#/media/File:Boarding_and_Alighting_Times_per_Passenger.svg")[#capped_image("print/Boarding_and_Alighting_Times_per_Passenger.svg", alt: "Boarding and Alighting Times per Passenger: Line chart of Off-board fares: Separate stops, Off-board fares: Same stops, All-door boarding, on-board tap: Separate stops, All-door boarding, on-board tap: Same stops, Front boarding: Separate stops, and Front boarding: Same stops by Door channels.")],
  caption: [Credit: ETA],
)

#figure(
  table(
    columns: 7,
    align: start,
    table.cell(rowspan: 2)[Door channels],
    table.cell(colspan: 2)[Off-board fares],
    table.cell(colspan: 2)[All-door boarding, on-board tap],
    table.cell(colspan: 2)[Front boarding],
    [Separate stops],
    [Same stops],
    [Separate stops],
    [Same stops],
    [Separate stops],
    [Same stops],
    [2],
    [2.36 s],
    [2.1 s],
    [2.96 s],
    [2.75 s],
    [4.06 s],
    [2.75 s],
    [3],
    [1.58 s],
    [1.4 s],
    [2.03 s],
    [2.2 s],
    [3.54 s],
    [2.75 s],
    [6],
    [0.88 s],
    [0.7 s],
    [1.13 s],
    [1.1 s],
    [2.09 s],
    [1.38 s],
    [8],
    [0.66 s],
    [0.53 s],
    [0.84 s],
    [0.83 s],
    [1.98 s],
    [1.38 s],
  ),
  caption: figure.caption(position: top)[Boarding and Alighting Times per Passenger],
  kind: "chart-data",
  supplement: none,
  numbering: none,
)

When there are separate stops for boarding and alighting, each passenger contributes to the bus’s total dwell time first when boarding, and then when alighting.#footnote[The computation is based on adding, for each passenger, the boarding and alighting time.
If there is all-door boarding, boarding time is 1.75 s times the percentage of passengers boarding through the busiest door if there is off-board fare collection, or 2.75 s times the same percentage if there is on-board tapping.
Front-door only boarding time is 2.75 s (the percentage is by definition 100%) if there are 2–3 channels, or 60% of that if there are 6–8 (representing a wider front door with two channels).
Alighting time is 1.75 s times the proportion of passengers through the busiest door channel.
With 8 channels, the proportions are (6/8) \* 25% = 18.75%.]
But when the same stops are used for a mix, while a passenger boards, others simultaneously alight, and therefore only the busier of the two processes (boarding and alighting) matters, and so, for the most part, the per-passenger dwell times are lower.

When the same stops are used for boarding and alighting, however, the #link(label("Passengers_per_Busiest_Door_Channel"))[Passengers per Busiest Door Channel] table must be modified.
For example, if there are 4 door channels, 2 used for boarding and 2 for alighting, then 50% of each channel is used for boarding or alighting, and not 35% per the table.
Moreover, the TCQSM assumes a #link("https://www.nationalacademies.org/read/29449/chapter/7#389")[20% increase]#super[#link(<src10>)[\[10\]]] in boarding and alighting time per passenger if the same door channel is used for both.
Despite the malus, because the time comes from only the larger of the two figures for boarding and alighting and not their sum, the overall figure is usually lower.#footnote[This is based on taking the maximum of boarding and alighting times per passenger.
If there’s all-door boarding with off-board fare collection, then this is 1.75 s/passenger \* 2/(number of channels) \* 120%.
With contactless payment, change 1.75 s to 2.75 s, but eliminate the 20% additional boarding time if there are only 2 channels, as passengers can distribute themselves to board through one door and alight through the other.
With front door boarding, the 20% additional boarding or alighting time vanishes, but boarding can only be done from one door channel if there are 2–3 channels or from two if there are 6–8 (representing a wider front door), giving 2.75 s/passenger or 1.375 s/passenger.]

= Time Benefits for New York City Transit

Per the 2019 National Transit Database, #link("https://www.transit.dot.gov/sites/fta.dot.gov/files/transit_agency_profile_doc/2019/20008.pdf")[buses on New York City Transit (NYCT)]#super[#link(<src11>)[\[11\]]] and the technically separate #link("https://www.transit.dot.gov/sites/fta.dot.gov/files/transit_agency_profile_doc/2019/20188.pdf")[MTA Bus Company]#super[#link(<src12>)[\[12\]]] averaged 53.5 boardings per revenue hour.
This includes SBS, which has prepayment and longer stop spacing, but not NYCT’s express buses, which have just one door and premium fares and are designed for point-to-point service from outlying neighborhoods to the Manhattan core.
Figures from 2019 are used because, during the pandemic and the recovery, #link("https://www.osc.ny.gov/files/reports/osdc/2026/pdf/2026-mta-july-plan-report.pdf")[fare evasion rose so much]#super[#link(<src13>)[\[13\]]], from #link("https://data.ny.gov/resource/uv5h-dfhp.json?$select=avg(fare_evasion)&$where=spatial_grain=%27system%27%20and%20time_grain=%27quarterly%27%20and%20quarter%20like%20%272019%25%27%20and%20trip_type=%27Local%27")[24% in 2019]#super[#link(<src14>)[\[14\]]]#footnote[Determined by #link("https://data.ny.gov/Transportation/MTA-Bus-Fare-Evasion-2019-to-Present/uv5h-dfhp/about_data#:~:text=surveys%20conducted%20by%20traffic%20checkers")[manual counting surveys]#super[#link(<src26>)[\[26\]]].] on local buses to #link("https://data.ny.gov/resource/uv5h-dfhp.json?$select=avg(fare_evasion)&$where=spatial_grain=%27system%27%20and%20time_grain=%27quarterly%27%20and%20quarter%20like%20%272025%25%27%20and%20trip_type=%27Local%27")[45% in 2025]#super[#link(<src15>)[\[15\]]]#footnote[Determined by #link("https://data.ny.gov/Transportation/MTA-Bus-Fare-Evasion-2019-to-Present/uv5h-dfhp/about_data#:~:text=Automated%20Passenger%20Counters")[automated passenger counters]#super[#link(<src27>)[\[27\]]] (APCs).], that the published figures are no longer reliable indicators of actual ridership.

Moving from two-door, two-channel buses to three-door, six-channel buses saves 1.4–1.5 seconds per passenger if there is already prepayment or 1.7–1.8 if there isn’t. Moving from three-door, three-channel articulated buses to four-door, eight-channel buses saves 0.9 seconds per passenger if there is already prepayment or 1.2–1.4 seconds if there isn’t. A large majority of NYCT’s fleet is standard-length.
Systemwide, one can expect to save 70–90 seconds per service hour, or 1.9–2.5% of the total travel time.#footnote[Computations: Standard, prepayment: 1.48 s = 2.36 s - 0.88 s (separate stops); 1.4 s = 2.1 s - 0.7 s (same stops) Standard, pay on board: 1.83 s = 2.96 s - 1.13 s (separate stops); 1.65 s = 2.75 s - 1.1 s (same stops) Articulated, prepayment: 0.92 s = 1.58 s - 0.66 s (separate stops); 0.87 s = 1.4 s - 0.53 s (same stops) Articulated, pay on board: 1.19 s = 2.03 s - 0.84 s (separate stops); 1.37 s = 2.2 s - 0.83 s (same stops) #link("https://sites.google.com/view/newyorkcitytransitfanpage/new-york-city-bus/all-active-bus-fleet/mta-new-york-city-bus-fleet")[25.7% of the NYCT bus fleet is articulated]#super[#link(<src28>)[\[28\]]] and so the weighted average, assuming prepayment, is ((0.743 \* 1.4875 s/pax) + (0.257 \* 0.91875 s/pax)) \* 53.5 pax/service hour = 72 s/service hour if there are separate stops or 68 s/service hour if it’s the same stops.
Without prepayment, the numbers are 89 s/service hour if there are separate stops and 84 s/service hour if there aren’t.]

MTA-wide, saving 1.9–2.5% of bus travel time translates to saving 5.0–6.6 million passenger-hours annually.#footnote[Total passenger hours are estimated by summing passenger miles / vehicle miles \* vehicle hours for NYCT local buses, NYCT SBS, and MTA Bus, giving #link("https://data.transportation.gov/resource/npsm-38gk.json?$query=select%20ntd_id,mode,sum(case(field%3D%27Passenger%20Miles%20Traveled%27,value))/sum(case(field%3D%27Vehicle%20Revenue%20Miles%27,value))*sum(case(field%3D%27Vehicle%20Revenue%20Hours%27,value))%20as%20h%20where%20report_year%3D%272019%27%20and%20ntd_id%20in(%2720008%27,%2720188%27)%20and%20mode%20in(%27MB%27,%27RB%27)%20group%20by%20ntd_id,mode%20%7C%3E%20select%20sum(h)%20as%20passenger_hours")[265 million in 2019]#super[#link(<src29>)[\[29\]]].]
Estimates for the value of time vary widely, but are usually #link("https://rpa.org/news/lab/what-it-means-to-save-time")[benchmarked to wages]#super[#link(<src16>)[\[16\]]] or #link("https://www.macrotrends.net/global-metrics/countries/usa/united-states/gdp-per-capita")[GDP per capita]#super[#link(<src17>)[\[17\]]], and #link("https://www.mta.info/document/23156#page=17")[using older MTA data]#super[#link(<src18>)[\[18\]]],#footnote[Table D.1-2 states the value of time in 2000 as \$15/hour.
Nominal GDP per capita US-wide has risen from \$36,330 in 2000 to \$94,128 in 2026, a factor of 2.59 increase, for \$38.86/hour.] we can provide one estimate of \$39/hour, for about \$195–255 million a year’s worth of benefits to passengers from faster buses.

= Cost Matters and North American Buses

While hardly a common sight, three-door buses are not a complete unknown in North America.
Some agencies have purchased them in limited numbers before, but few have strayed far from the long-established status quo.
Understanding why, however, requires understanding the North American bus industry at large, the various protectionist regulations, and the potential advantages of international supply chains that much of North America has yet to see.

North American buses are straightforwardly both more expensive and technologically inferior compared to their counterparts in much of the rest of the world.
Our bus market is oligopolistic, dominated by a small number of mostly homegrown manufacturers producing smaller numbers of vehicles than international firms and often not competing with each other directly.
Fueling this in the United States is a federal “Buy America” mandate requiring buses to have 70% of component costs and all final assembly performed domestically to be eligible for federal grants.
Canada has a similar mandate for federally funded procurement, but unlike in the United States, it’s rare for federal funding to go to buses.
Provincial rules, which matter more for bus purchases, vary: Ontario and Quebec require buses to be sourced in-province, but British Columbia does not.
However, because of the close ties between U.S. and Canadian transit professions, and a long history of purchasing domestic buses nonetheless, procurement culture at Canadian agencies differs little from that of their U.S. counterparts.

Procurement standards across North America are also rarely homogenized.
Even if the range of bus models is limited, the options available to agencies are vast, and vary significantly across orders.
A #link("https://enotrans.org/eno-resources/customization-competition-and-costs-findings-and-recommendations-for-the-u-s-transit-bus-industry/")[report from the Eno Center for Transportation]#super[#link(<src19>)[\[19\]]] found that a bus manufacturer can support 95 unique window configurations in a single year, and that three of the U.S.’s largest transit agencies each have a unique specification for air-conditioning fan belt covers.
The result is production line inefficiency, resulting in higher costs and longer lead times, and even some manufacturers refusing to bid on many orders, further increasing monopolization.
In contrast, France and Italy both have standardized procurement with public itemized pricing, which we use in our database; costs for individual purchases follow these standards.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/three-doors-open/#/media/File:Cost_of_40_ft_Buses_by_Fuel_Type_in_2026_USD.svg")[#capped_image("print/Cost_of_40_ft_Buses_by_Fuel_Type_in_2026_USD.svg", alt: "Cost of 40 ft Buses by Fuel Type in 2026 USD: Column chart of Median Cost per Bus (France and North America) for each Fuel Type.")],
  caption: [Credit: ETA],
)

#figure(
  table(
    columns: 3,
    align: start,
    [Fuel Type],
    [France],
    [North America],
    [BEB],
    [\$802,293],
    [\$1,168,006],
    [CNG],
    [\$457,044],
    [\$703,618],
    [Diesel],
    [\$432,152],
    [\$633,138],
    [Hybrid],
    [\$478,107],
    [\$941,174],
    [Hydrogen],
    [\$957,392],
    [\$1,403,065],
    [Trolleybus],
    [\$718,044],
    [\$1,365,375],
  ),
  caption: figure.caption(position: top)[Cost of 40 ft Buses by Fuel Type in 2026 USD],
  kind: "chart-data",
  supplement: none,
  numbering: none,
)

Bus costs typically increase linearly with length for a given model and propulsion type.
However, comparing French buses to North American equivalents reveals a clear cost premium in North America.
The median diesel bus costs around \$36,000 per meter of length in France, but over \$50,000 in North America.
For hybrid buses, the difference is even starker: the median hybrid costs \$40,000 per meter in France, but \$78,000 in North America.
For less than the price of a median diesel bus in North America, a European agency can buy an equivalent hybrid.

These extra costs and production inefficiencies often mean that some customizations that are necessary for case-specific operations cannot be supplied.
Five North American cities—Dayton, Philadelphia, San Francisco, Seattle, and Vancouver—operate trolleybus systems.
Orders from these systems are small in number relative to other propulsion types, attaching a cost and time premium to trolleybus procurement.
For its RapidRide G Line route, Seattle’s #link("https://www.seattletimes.com/seattle-news/transportation/metro-and-seattle-promised-electric-trolleybuses-on-a-new-madison-rapidride-turns-out-that-wont-work/")[King County Metro sought a highly bespoke vehicle]#super[#link(<src20>)[\[20\]]] from an industry well-used to customization, requesting a 60 ft trolleybus with doors on the left side to handle island platforms in a median.
While both of these features were available from New Flyer, the sole North American trolleybus manufacturer, King County Metro was informed that it was not possible to provide a bus to those specifications given the limits of production capacity.
The line was forced to open using diesel-hybrid buses, forgoing its zero-emission goal.

= Breaking the Mold: Three-Door Buses in North America

While the North American bus industry has remained largely stagnant, there have been attempts to break through.
A small number of agencies have ordered and operated three-door buses in the recent past, and a new order being delivered this year may portend a radical step forward.

The first major order of three-door buses came from AC Transit in Northern California.
These were produced by Belgian manufacturer Van Hool and entered service in 2003.
These buses appeared when low-floor buses were still a novelty in much of North America, and were ordered in part to transform AC Transit into a more modern system.
However, at the time the buses were #link("https://eastbayexpress.com/the-buses-from-hell-1/")[criticized]#super[#link(<src21>)[\[21\]]] for their high costs (not being eligible for federal funds) and were received poorly by drivers and passengers.
AC Transit faced a budget crisis soon after ordering the buses, and #link("https://ggwash.org/view/93740/the-circulator-is-dead-long-live-the-circulator")[sold several]#super[#link(<src22>)[\[22\]]] to Washington, DC’s Circulator system, having never run them in revenue service.
Both agencies believed that the third door lacked merit, and coupled with frustrations with the specific model of bus, returned to ordering two-door buses from Van Hool and other manufacturers.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/three-doors-open/#/media/File:Solaris-video-frame-mt-pleasant-jul21.jpg")[#capped_image("print/Solaris-video-frame-mt-pleasant-jul21.jpg", alt: "A Solaris Trollino 12 on a test run in Vancouver.")],
  caption: [A Solaris Trollino 12 on a test run in Vancouver. \
  #link("https://commons.wikimedia.org/wiki/File:Solaris-video-frame-mt-pleasant-jul21.jpg")[Credit: Akana-tel]#super[#link(<src23>)[\[23\]]]],
)

The most recent foray into three-door buses comes in the form of Vancouver’s trolleybus fleet renewal program.
With New Flyer being the only domestic source of trolleybuses, Vancouver’s transit agency, TransLink, and its bus division, Coast Mountain Bus Company (CMBC), selected Polish manufacturer Solaris and its Trollino platform.
In its initial offer, Solaris kept to the North American tradition of a two-door vehicle.
However, during consultation with TransLink’s advisory board and with trolleybus riders, many were interested in better passenger circulation and shorter waits for boarding and alighting.
CMBC procurement officials saw an opportunity to take advantage of Solaris’ 100% low-floor platform and three doors as a common option for their order.
Including associated equipment and systems, the additional door costs an additional C\$20,000 relative to a two-door equivalent, an approximately 1% difference in price; the total cost for the 40 ft Trollinos is around C\$1.7 million, while a 60 ft variant with four doors is around C\$2 million.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/three-doors-open/#/media/File:Solaris_trolly_bus_20260722_Web_021.jpg")[#capped_image("print/Solaris_trolly_bus_20260722_Web_021.jpg", alt: "Second and third doors on a Vancouver Trollino")],
  caption: [Second and third doors on a Vancouver Trollino \
  #link("https://buzzer.translink.ca/2026/07/introducing-metro-vancouvers-newest-trolleybus/")[Credit: TransLink]#super[#link(<src24>)[\[24\]]]],
)

The innovations on the Solaris buses go far beyond the additional doors, however, and indeed represent a leap forward from typical North American bus design.
The Trollinos (13.7 t) are around a metric ton lighter than the New Flyer E40LFR (14.6 t), which they are slated to replace, even while including a 60 kWh battery#footnote[According to the CMBC interviewee, in contrast with the standard #link("https://www.solarisbus.com/public/assets/Biuro_prasowe/Innotrans/Solaris_Trollino_12_technical_specification_en.pdf")[Solaris Trollino 12 spec]#super[#link(<src30>)[\[30\]]], which has a 58 kWh battery.] for off-wire operation.
In part, this is achieved by an all-new chassis design purpose-built for electric power, in contrast to North American electric buses, which are typically adapted from their diesel counterparts.
Additional weight savings come from incorporating European construction techniques: whereas window glass on North American buses is placed in frames mounted to the body, most European buses use bonded glass similar to that used in most automobiles.
Bonded glass is capable of taking some of the structural loads imposed on the vehicle body, reducing the need for separate load-bearing structures and thus total weight.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/three-doors-open/#/media/File:Solaris_trolly_bus_20260722_Web_012.jpg")[#capped_image("print/Solaris_trolly_bus_20260722_Web_012.jpg", alt: "The interior view of a Vancouver Trollino showing its fully low floor.")],
  caption: [The interior view of a Vancouver Trollino showing its fully low floor.#footnote[The navigable floor space is low floor, but not some of the foot holds.] \
  #link("https://buzzer.translink.ca/2026/07/introducing-metro-vancouvers-newest-trolleybus/")[Credit: TransLink]#super[#link(<src24>)[\[24\]]]],
)

The Trollinos also bring new improvements to accessibility that many North American buses lack.
The whole bus is low-floor, allowing passengers with limited mobility to access its full length rather than needing to climb a short stair to reach the rear third of the bus.
While this change does require some seats to be mounted on elevated platforms, the total number of seats accessible to disabled riders increases, and all priority seats are level with the floor.
These buses are also the first in North America to incorporate independent suspension, improving ride quality and comfort, especially for those with chronic pain or other disabilities.
Indeed, two interviewees with chronic pain described the back pain coming from riding a bus in Denver due to potholes on a road that, in a car, never gave them trouble; they contrasted it with their experience in Sydney, where the buses never gave them such pain, which can be ascribed to the different suspension from that used in North America.

Introducing a completely new vehicle to an existing system comes with some teething troubles.
While maintenance costs for the Solaris buses are not expected to differ significantly from prior orders, their introduction faces headwinds from conservative maintenance departments and management.
North American bus chassis, engines, and powertrains have changed little in the past several decades, and many agencies are reluctant to change now.
An interviewee at CMBC involved with the introduction of the Trollino fleet noted that “Maintenance doesn’t like anything newer than 1960.”
None of this, of course, is any excuse to maintain the status quo; buses built to international standards and practices are clearly superior in cost, efficiency, and passenger comfort to their North American domestic counterparts, and as CMBC shows, agencies are able to adapt.

= A Way Forward

As planners, politicians, and the public embrace buses as an integral part of sustainable transportation in North America, we should be looking at the ways we can improve service and the rider experience.
BRT, fancy stops, and signal priority get a lot of credit for speeding up service, but to get the most out of our buses, we need to be looking at the more mundane things common around the world that we should adopt.
Three-door buses and their associated benefits are a prime example; this unassuming change to how we design our buses can save considerable travel time and put money back into the pockets of transit riders.
It will also improve crowding conditions and make finding space on a bus easier.
As has been seen with Vancouver’s Trollinos, the adoption of European-style buses yields improvements far beyond just crowding and dwells, with the new vehicles being far superior in efficiency, accessibility, and passenger comfort to their domestic counterparts.

However, if we want to see these advantages in North America, we have to look ourselves in the mirror and think critically about how we procure our transit vehicles.
Protectionist domestic content requirements and agency conservatism have left us buying worse buses that cost more, keeping us technologically stuck in the past and impeding our zero-emission transition.
The MTA is now #link("https://nyc.streetsblog.org/2026/11/25/how-the-mta-plans-to-build-up-americas-bus-manufacturing-base")[considering European and Asian manufacturers]#super[#link(<src25>)[\[25\]]],#footnote[This pilot was announced shortly prior to the publication of this report.
Future ETA reports will have more to say about it and the future of vehicle (bus or rail) procurement in North America.] after becoming fed up with domestic options just like Vancouver did.
Vancouver and now the MTA’s actions should be the beginning of a trend.
If the North American transit industry wants to get on par with the best international examples, it has to open itself up to the international transit world and learn new ways we can make our rider experiences better.
It’s time for North America to break out of its bubble; there’s so much we’re missing out on.

= Sources

#[
#set par(justify: false)
#set text(hyphenate: false)
+ (archived #link("https://web.archive.org/web/20261216015439/https://www.flickr.com/photos/theisbman/52579353189/")[Dec 16, 2026]) #link("https://www.flickr.com/photos/theisbman/52579353189/")[flickr.com/photos/theisbman/52579353189/] <src1>
+ (archived #link("https://web.archive.org/web/20250114054208/https://commons.wikimedia.org/wiki/File:Interior_of_a_Peter_Witt_streetcar_of_the_TTC,_showing_the_pay_upon_exit_system.jpg")[Jan 14, 2025]) #link("https://commons.wikimedia.org/wiki/File:Interior_of_a_Peter_Witt_streetcar_of_the_TTC,_showing_the_pay_upon_exit_system.jpg")[#box[commons.wikimedia.org/wiki/File:Interior\_of\_a\_Peter\_Witt\_streetcar\_of\_the\_TTC,]#box[\_showing\_the\_pay\_upon\_exit\_system.jpg]] <src2>
+ (archived #link("https://web.archive.org/web/20241125051507/https://escholarship.org/uc/item/4jq618k5")[Nov 25, 2024]) #link("https://escholarship.org/uc/item/4jq618k5")[escholarship.org/uc/item/4jq618k5] <src3>
+ (archived #link("https://web.archive.org/web/20260713192257/https://www.governor.ny.gov/news/governor-hochul-and-mayor-mamdani-unveil-historic-plan-build-fastest-best-bus-system-new-york")[Jul 13, 2026]) #link("https://www.governor.ny.gov/news/governor-hochul-and-mayor-mamdani-unveil-historic-plan-build-fastest-best-bus-system-new-york")[governor.ny.gov/news/governor-hochul-and-mayor-mamdani-unveil-historic-plan-build-fastest-best-bus-system-new-york] <src4>
+ (archived #link("https://web.archive.org/web/20261125005645/https://www.nationalacademies.org/read/29449/chapter/7")[Nov 25, 2026]) #link("https://www.nationalacademies.org/read/29449/chapter/7")[nationalacademies.org/read/29449/chapter/7] <src5>
+ (archived #link("https://web.archive.org/web/20261125005645/https://www.nationalacademies.org/read/29449/chapter/7#320")[Nov 25, 2026]) #link("https://www.nationalacademies.org/read/29449/chapter/7#320")[nationalacademies.org/read/29449/chapter/7\#320] <src6>
+ (archived #link("https://web.archive.org/web/20261125005645/https://www.nationalacademies.org/read/29449/chapter/7#388")[Nov 25, 2026]) #link("https://www.nationalacademies.org/read/29449/chapter/7#388")[nationalacademies.org/read/29449/chapter/7\#388] <src7>
+ (archived #link("https://web.archive.org/web/20261029194204/https://onlinepubs.trb.org/onlinepubs/tcrp/tcrp_webdoc_6-a.pdf#[0,{%22name%22:%22FitH%22},795]")[Oct 29, 2026]) #link("https://onlinepubs.trb.org/onlinepubs/tcrp/tcrp_webdoc_6-a.pdf#[0,{%22name%22:%22FitH%22},795]")[#box[onlinepubs.trb.org/onlinepubs/tcrp/tcrp\_webdoc\_6-a.pdf\#\[0,]#box[{]#box[%22name]#box[%22:]#box[%22FitH]#box[%22},]#box[795\]]] <src8>
+ (archived #link("https://web.archive.org/web/20260518003251id_/https://www.mta.info/document/160201#page=15")[May 18, 2026]) #link("https://www.mta.info/document/160201#page=15")[#box[mta.info/document/160201\#page=]#box[15]] <src9>
+ (archived #link("https://web.archive.org/web/20261125005645/https://www.nationalacademies.org/read/29449/chapter/7#389")[Nov 25, 2026]) #link("https://www.nationalacademies.org/read/29449/chapter/7#389")[nationalacademies.org/read/29449/chapter/7\#389] <src10>
+ (archived #link("https://web.archive.org/web/20261124031026/https://www.transit.dot.gov/sites/fta.dot.gov/files/transit_agency_profile_doc/2019/20008.pdf")[Nov 24, 2026]) #link("https://www.transit.dot.gov/sites/fta.dot.gov/files/transit_agency_profile_doc/2019/20008.pdf")[transit.dot.gov/sites/fta.dot.gov/files/transit\_agency\_profile\_doc/2019/20008.pdf] <src11>
+ (archived #link("https://web.archive.org/web/20261124021117/https://www.transit.dot.gov/sites/fta.dot.gov/files/transit_agency_profile_doc/2019/20188.pdf")[Nov 24, 2026]) #link("https://www.transit.dot.gov/sites/fta.dot.gov/files/transit_agency_profile_doc/2019/20188.pdf")[transit.dot.gov/sites/fta.dot.gov/files/transit\_agency\_profile\_doc/2019/20188.pdf] <src12>
+ (archived #link("https://web.archive.org/web/20261114055046/https://www.osc.ny.gov/files/reports/osdc/2026/pdf/2026-mta-july-plan-report.pdf")[Nov 14, 2026]) #link("https://www.osc.ny.gov/files/reports/osdc/2026/pdf/2026-mta-july-plan-report.pdf")[osc.ny.gov/files/reports/osdc/2026/pdf/2026-mta-july-plan-report.pdf] <src13>
+ (archived #link("https://web.archive.org/web/20261217083447/https://data.ny.gov/resource/uv5h-dfhp.json?$select=avg(fare_evasion)&$where=spatial_grain=%27system%27%20and%20time_grain=%27quarterly%27%20and%20quarter%20like%20%272019%25%27%20and%20trip_type=%27Local%27")[Dec 17, 2026]) #link("https://data.ny.gov/resource/uv5h-dfhp.json?$select=avg(fare_evasion)&$where=spatial_grain=%27system%27%20and%20time_grain=%27quarterly%27%20and%20quarter%20like%20%272019%25%27%20and%20trip_type=%27Local%27")[#box[data.ny.gov/resource/uv5h-dfhp.json?]#box[\$select=]#box[avg(fare\_evasion)&]#box[\$where=]#box[spatial\_grain=]#box[%27system]#box[%27]#box[%20and]#box[%20time\_grain=]#box[%27quarterly]#box[%27]#box[%20and]#box[%20quarter]#box[%20like]#box[%20]#box[%272019]#box[%25]#box[%27]#box[%20and]#box[%20trip\_type=]#box[%27Local]#box[%27]] <src14>
+ (archived #link("https://web.archive.org/web/20261217084128/https://data.ny.gov/resource/uv5h-dfhp.json?$select=avg(fare_evasion)&$where=spatial_grain=%27system%27%20and%20time_grain=%27quarterly%27%20and%20quarter%20like%20%272025%25%27%20and%20trip_type=%27Local%27")[Dec 17, 2026]) #link("https://data.ny.gov/resource/uv5h-dfhp.json?$select=avg(fare_evasion)&$where=spatial_grain=%27system%27%20and%20time_grain=%27quarterly%27%20and%20quarter%20like%20%272025%25%27%20and%20trip_type=%27Local%27")[#box[data.ny.gov/resource/uv5h-dfhp.json?]#box[\$select=]#box[avg(fare\_evasion)&]#box[\$where=]#box[spatial\_grain=]#box[%27system]#box[%27]#box[%20and]#box[%20time\_grain=]#box[%27quarterly]#box[%27]#box[%20and]#box[%20quarter]#box[%20like]#box[%20]#box[%272025]#box[%25]#box[%27]#box[%20and]#box[%20trip\_type=]#box[%27Local]#box[%27]] <src15>
+ (archived #link("https://web.archive.org/web/20260712003433/https://rpa.org/news/lab/what-it-means-to-save-time")[Jul 12, 2026]) #link("https://rpa.org/news/lab/what-it-means-to-save-time")[rpa.org/news/lab/what-it-means-to-save-time] <src16>
+ (archived #link("https://web.archive.org/web/20260913230628/https://www.macrotrends.net/global-metrics/countries/usa/united-states/gdp-per-capita")[Sep 13, 2026]) #link("https://www.macrotrends.net/global-metrics/countries/usa/united-states/gdp-per-capita")[macrotrends.net/global-metrics/countries/usa/united-states/gdp-per-capita] <src17>
+ (archived #link("https://web.archive.org/web/20260407105540id_/https://www.mta.info/document/23156#page=17")[Apr 7, 2026]) #link("https://www.mta.info/document/23156#page=17")[#box[mta.info/document/23156\#page=]#box[17]] <src18>
+ (archived #link("https://web.archive.org/web/20261125005659/https://enotrans.org/eno-resources/customization-competition-and-costs-findings-and-recommendations-for-the-u-s-transit-bus-industry/")[Nov 25, 2026]) #link("https://enotrans.org/eno-resources/customization-competition-and-costs-findings-and-recommendations-for-the-u-s-transit-bus-industry/")[enotrans.org/eno-resources/customization-competition-and-costs-findings-and-recommendations-for-the-u-s-transit-bus-industry/] <src19>
+ (archived #link("https://web.archive.org/web/20260227093605/https://www.seattletimes.com/seattle-news/transportation/metro-and-seattle-promised-electric-trolleybuses-on-a-new-madison-rapidride-turns-out-that-wont-work/")[Feb 27, 2026]) #link("https://www.seattletimes.com/seattle-news/transportation/metro-and-seattle-promised-electric-trolleybuses-on-a-new-madison-rapidride-turns-out-that-wont-work/")[seattletimes.com/seattle-news/transportation/metro-and-seattle-promised-electric-trolleybuses-on-a-new-madison-rapidride-turns-out-that-wont-work/] <src20>
+ (archived #link("https://web.archive.org/web/20260928102533/https://eastbayexpress.com/the-buses-from-hell-1/")[Sep 28, 2026]) #link("https://eastbayexpress.com/the-buses-from-hell-1/")[eastbayexpress.com/the-buses-from-hell-1/] <src21>
+ (archived #link("https://web.archive.org/web/20260303165342/https://ggwash.org/view/93740/the-circulator-is-dead-long-live-the-circulator")[Mar 3, 2026]) #link("https://ggwash.org/view/93740/the-circulator-is-dead-long-live-the-circulator")[ggwash.org/view/93740/the-circulator-is-dead-long-live-the-circulator] <src22>
+ (versioned #link("https://commons.wikimedia.org/w/index.php?title=File%3ASolaris-video-frame-mt-pleasant-jul21.jpg&oldid=1284003306")[Dec 4, 2026]) #link("https://commons.wikimedia.org/wiki/File:Solaris-video-frame-mt-pleasant-jul21.jpg")[commons.wikimedia.org/wiki/File:Solaris-video-frame-mt-pleasant-jul21.jpg] <src23>
+ (archived #link("https://web.archive.org/web/20261125220305/https://buzzer.translink.ca/2026/07/introducing-metro-vancouvers-newest-trolleybus/")[Nov 25, 2026]) #link("https://buzzer.translink.ca/2026/07/introducing-metro-vancouvers-newest-trolleybus/")[buzzer.translink.ca/2026/07/introducing-metro-vancouvers-newest-trolleybus/] <src24>
+ (archived #link("https://web.archive.org/web/20261202193737/https://nyc.streetsblog.org/2026/11/25/how-the-mta-plans-to-build-up-americas-bus-manufacturing-base")[Dec 2, 2026]) #link("https://nyc.streetsblog.org/2026/11/25/how-the-mta-plans-to-build-up-americas-bus-manufacturing-base")[nyc.streetsblog.org/2026/11/25/how-the-mta-plans-to-build-up-americas-bus-manufacturing-base] <src25>
+ (archived #link("https://web.archive.org/web/20261217083450/https://data.ny.gov/Transportation/MTA-Bus-Fare-Evasion-2019-to-Present/uv5h-dfhp/about_data#:~:text=surveys%20conducted%20by%20traffic%20checkers")[Dec 17, 2026]) #link("https://data.ny.gov/Transportation/MTA-Bus-Fare-Evasion-2019-to-Present/uv5h-dfhp/about_data#:~:text=surveys%20conducted%20by%20traffic%20checkers")[data.ny.gov/Transportation/MTA-Bus-Fare-Evasion-2019-to-Present/uv5h-dfhp/about\_data] <src26>
+ (archived #link("https://web.archive.org/web/20261217083450/https://data.ny.gov/Transportation/MTA-Bus-Fare-Evasion-2019-to-Present/uv5h-dfhp/about_data#:~:text=Automated%20Passenger%20Counters")[Dec 17, 2026]) #link("https://data.ny.gov/Transportation/MTA-Bus-Fare-Evasion-2019-to-Present/uv5h-dfhp/about_data#:~:text=Automated%20Passenger%20Counters")[data.ny.gov/Transportation/MTA-Bus-Fare-Evasion-2019-to-Present/uv5h-dfhp/about\_data] <src27>
+ (archived #link("https://web.archive.org/web/20260304162644/https://sites.google.com/view/newyorkcitytransitfanpage/new-york-city-bus/all-active-bus-fleet/mta-new-york-city-bus-fleet")[Mar 4, 2026]) #link("https://sites.google.com/view/newyorkcitytransitfanpage/new-york-city-bus/all-active-bus-fleet/mta-new-york-city-bus-fleet")[sites.google.com/view/newyorkcitytransitfanpage/new-york-city-bus/all-active-bus-fleet/mta-new-york-city-bus-fleet] <src28>
+ (archived #link("https://web.archive.org/web/20261217084138/https://data.transportation.gov/resource/npsm-38gk.json?$query=select%20ntd_id,mode,sum(case(field%3D%27Passenger%20Miles%20Traveled%27,value))/sum(case(field%3D%27Vehicle%20Revenue%20Miles%27,value))*sum(case(field%3D%27Vehicle%20Revenue%20Hours%27,value))%20as%20h%20where%20report_year%3D%272019%27%20and%20ntd_id%20in(%2720008%27,%2720188%27)%20and%20mode%20in(%27MB%27,%27RB%27)%20group%20by%20ntd_id,mode%20%7C%3E%20select%20sum(h)%20as%20passenger_hours")[Dec 17, 2026]) #link("https://data.transportation.gov/resource/npsm-38gk.json?$query=select%20ntd_id,mode,sum(case(field%3D%27Passenger%20Miles%20Traveled%27,value))/sum(case(field%3D%27Vehicle%20Revenue%20Miles%27,value))*sum(case(field%3D%27Vehicle%20Revenue%20Hours%27,value))%20as%20h%20where%20report_year%3D%272019%27%20and%20ntd_id%20in(%2720008%27,%2720188%27)%20and%20mode%20in(%27MB%27,%27RB%27)%20group%20by%20ntd_id,mode%20%7C%3E%20select%20sum(h)%20as%20passenger_hours")[#box[data.transportation.gov/resource/npsm-38gk.json?]#box[\$query=]#box[select]#box[%20ntd\_id,]#box[mode,]#box[sum(case(field]#box[%3D]#box[%27Passenger]#box[%20Miles]#box[%20Traveled]#box[%27,]#box[value))/sum(case(field]#box[%3D]#box[%27Vehicle]#box[%20Revenue]#box[%20Miles]#box[%27,]#box[value))\*sum(case(field]#box[%3D]#box[%27Vehicle]#box[%20Revenue]#box[%20Hours]#box[%27,]#box[value))]#box[%20as]#box[%20h]#box[%20where]#box[%20report\_year]#box[%3D]#box[%272019]#box[%27]#box[%20and]#box[%20ntd\_id]#box[%20in(]#box[%2720008]#box[%27,]#box[%2720188]#box[%27)]#box[%20and]#box[%20mode]#box[%20in(]#box[%27MB]#box[%27,]#box[%27RB]#box[%27)]#box[%20group]#box[%20by]#box[%20ntd\_id,]#box[mode]#box[%20]#box[%7C]#box[%3E]#box[%20select]#box[%20sum(h)]#box[%20as]#box[%20passenger\_hours]] <src29>
+ (archived #link("https://web.archive.org/web/20261026204627/https://www.solarisbus.com/public/assets/Biuro_prasowe/Innotrans/Solaris_Trollino_12_technical_specification_en.pdf")[Oct 26, 2026]) #link("https://www.solarisbus.com/public/assets/Biuro_prasowe/Innotrans/Solaris_Trollino_12_technical_specification_en.pdf")[solarisbus.com/public/assets/Biuro\_prasowe/Innotrans/Solaris\_Trollino\_12\_technical\_specification\_en.pdf] <src30>
]
