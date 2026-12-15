#import "template.typ": capped_image, publication, video_warning

#show: publication.with(
  title: "Digging Out of a Very Deep Hole: Saving Billions on 125th Street",
  headline: [Digging Out of a Very Deep Hole:],
  subtitle: [Saving Billions on 125th Street],
  phase: "",
  dateline: "August 19, 2026",
  contributors: ([#link("https://www.etany.org/about-us#:~:text=Madison%20Feinberg")[Madison Feinberg]], [#link("https://www.etany.org/about-us#:~:text=Robert%20Hale")[Robert Hale]], "Darius Jankauskas", "Tim Lazaroff", [#link("https://www.etany.org/about-us#:~:text=Alon%20Levy")[Alon Levy]], [#link("https://www.etany.org/about-us#:~:text=Blair%20Lorenzo")[Blair Lorenzo]], [#link("https://www.etany.org/about-us#:~:text=William%20Meehan")[William Meehan]], [#link("https://www.etany.org/about-us#:~:text=Khyber%20Sen")[Khyber Sen]], "Franklin Tang", ),
  contributors_note: "We wish to acknowledge the following ETA members who contributed to this report, and without whose hard work it would not be possible:",
  warnings: (
    [write #raw("Image Source") as a #raw("Source:") line above the image instead; it takes a URL as well: #link("https://www.flickr.com/photo_download.gne?id=8475914281&secret=4efa092c06&size=o&source=photoPageEngagement")[#raw("https://www.flickr.com/photo_download.gne?id=8475914281&secret=4efa092c06&size=o&source=photoPageEngagement")]],
    [write #raw("Image Source") as a #raw("Source:") line above the image instead; it takes a URL as well: #link("https://mmbiz.qpic.cn/mmbiz_jpg/R3QIfMDE0S8gZDEZoDp8r03hqSf32rQ8sC8poo18ZicPdd2e3RCMhCgKibrXHdwWEibmd29jWrRWxpgE8hf25f9FA/")[#raw("https://mmbiz.qpic.cn/mmbiz_jpg/R3QIfMDE0S8gZDEZoDp8r03hqSf32rQ8sC8poo18ZicPdd2e3RCMhCgKibrXHdwWEibmd29jWrRWxpgE8hf25f9FA/")]],
    [write #raw("Image Source") as a #raw("Source:") line above the image instead; it takes a URL as well: #link("https://mmbiz.qpic.cn/mmbiz_png/ZHDc6XLp5hBdZC053hhqPT42S3vG38tCIgluQfqJmxdOIARqrQMFiaFWFeX6MNEhx8mibVnB36mrTicQicNA5Jzh0Q/")[#raw("https://mmbiz.qpic.cn/mmbiz_png/ZHDc6XLp5hBdZC053hhqPT42S3vG38tCIgluQfqJmxdOIARqrQMFiaFWFeX6MNEhx8mibVnB36mrTicQicNA5Jzh0Q/")]],
    [write #raw("Image Source") as a #raw("Source:") line above the image instead; it takes a URL as well: #link("https://upload.wikimedia.org/wikipedia/commons/d/d9/W125irtjeh.JPG")[#raw("https://upload.wikimedia.org/wikipedia/commons/d/d9/W125irtjeh.JPG")]],
    [write #raw("Image Source") as a #raw("Source:") line above the image instead; it takes a URL as well: #link("https://upload.wikimedia.org/wikipedia/commons/2/27/72nd_Street_IRT_Broadway_013.JPG")[#raw("https://upload.wikimedia.org/wikipedia/commons/2/27/72nd_Street_IRT_Broadway_013.JPG")]],
    [write #raw("Image Source") as a #raw("Source:") line above the image instead; it takes a URL as well: #link("https://ars.els-cdn.com/content/image/1-s2.0-S2214509525014135-gr2_lrg.jpg")[#raw("https://ars.els-cdn.com/content/image/1-s2.0-S2214509525014135-gr2_lrg.jpg")]],
    [write #raw("Image Source") as a #raw("Source:") line above the image instead; it takes a URL as well: #link("https://storage.ghost.io/c/19/31/1931222a-d1c5-42ac-8932-2ee3ac1f8927/content/images/old-theurbanist-org/wp-content/uploads/2026/01/nyc-mta-116th-station-design.png")[#raw("https://storage.ghost.io/c/19/31/1931222a-d1c5-42ac-8932-2ee3ac1f8927/content/images/old-theurbanist-org/wp-content/uploads/2026/01/nyc-mta-116th-station-design.png")]],
    [unfinished text in the document: #raw("SVG: TODO")],
    [write #raw("Image Source") as a #raw("Source:") line above the image instead; it takes a URL as well: #link("https://www.theurbanist.org/content/images/2026/03/image-9.png")[#raw("https://www.theurbanist.org/content/images/2026/03/image-9.png")]],
    [write #raw("Image Source") as a #raw("Source:") line above the image instead; it takes a URL as well: #link("https://www.metro4milano.it/wordpress/wp-content/uploads/2016/09/galleria-tratta-centrale.jpg")[#raw("https://www.metro4milano.it/wordpress/wp-content/uploads/2016/09/galleria-tratta-centrale.jpg")]],
    [write #raw("Image Source") as a #raw("Source:") line above the image instead; it takes a URL as well: #link("https://www.flickr.com/photo_download.gne?id=4490800374&secret=db20eed4be&size=o&source=photoPageEngagement")[#raw("https://www.flickr.com/photo_download.gne?id=4490800374&secret=db20eed4be&size=o&source=photoPageEngagement")]],
    [write #raw("Image Source") as a #raw("Source:") line above the image instead; it takes a URL as well: #link("https://pedestrianobservations.com/wp-content/uploads/2025/06/1000024411.jpg")[#raw("https://pedestrianobservations.com/wp-content/uploads/2025/06/1000024411.jpg")]],
    [write #raw("Image Source") as a #raw("Source:") line above the image instead; it takes a URL as well: #link("https://londonreconnections.com/content/images/2026/01/diagram-station-edouard-montpetit-REM.png")[#raw("https://londonreconnections.com/content/images/2026/01/diagram-station-edouard-montpetit-REM.png")]],
    [9 images are unnamed, so each publishes under a hash; give each a #raw("Source:") line naming its file:#list([#raw("img-6fb0f9c4"): Composite image of the MTA’s SAS West St Nicholas Av station diagram a...], [#raw("img-4b8ff8de"): One of the two massive caverns blasted out of bedrock 140 ft below Gra...], [#raw("img-f5b8dae7"): Cross-section of Zhongsheng station.], [#raw("img-6a139fa2"): Cross-section of the pipe-jacking at Jing’an Temple station.], [#raw("img-44bf278f"): Station length as a percentage of platform length.], [#raw("img-2a097531"): The nearly 10-story ventilation structure at 69 St and 2 Av on SAS Pha...], [#raw("img-3230dd0e"): The engineering schematic of the Port Authority’s 1957 plans to connec...], [#raw("img-e47b1bdb"): A cross-section of the Steinway tubes, which carry the 7 under the Eas...], [#raw("img-d4734d4b"): A photo inside the Freedom Tunnel, showing room for 4 tracks.], )],
    [7 suggestions still open on this tab; the build publishes the document without them, as it reads today],
    [2 comment threads still open on this tab],
    [1 link shows its URL as its text; give it words in the doc:#list([#link("https://link.nfpa.org/free-access/publications/130/2026")[#raw("https://link.nfpa.org/free-access/publications/130/2026")]], )],
    [the #raw("Header") section has no #raw("SME/Liaison:") line],
    [the #raw("Header") section has no #raw("Goals:") line],
    [the #raw("Header") section has no #raw("Audience:") line],
    [the #raw("Header") section has no #raw("Social Title Card:") line],
    [#raw("SEO Description:") is 398 characters, over the 300 a search result shows:#quote(block: true)[A 125 St subway should be a slam dunk. But at \$7.7B and with stations more than 100 ft underground, it would be the most expensive subway in the world, and cost riders more than 5 minutes every trip before ever stepping on a train. By using international best practices & building more shallowly, how#strike[ever, NY would not only be able to build more for less, but would also save riders time every day.]]],
    [style: #raw("125th Street") should be #raw("125 St"): #raw("Saving Billions on 125th Street")],
    [style: #raw("125th Street") should be #raw("125 St"): #raw("...enue Subway (SAS) west across 125th Street (SAS West) should be a slam d...")],
    [style: #raw("Second Ave Subway") should be #raw("Second Avenue Subway"): #raw("...nflation-adjusted cost of the Second Ave Subway’s first phase, a project that...")],
    [style: #raw("130 feet") should be #raw("130 ft"): #raw("...with stations between 100 and 130 feet beneath the surface. Accordin...")],
    [style: an apostrophe should be #raw("’"), not #raw("'"): #raw("...t of subway construction. That's why, in most projects, stati...")],
    [style: an apostrophe should be #raw("’"), not #raw("'"): #raw("...ould become GCM, however, didn't begin until 1999, with const...")],
    [style: an apostrophe should be #raw("’"), not #raw("'"): #raw("... finally starting in 2006. GCM's original sin came early on i...")],
    [style: an apostrophe should be #raw("’"), not #raw("'"): #raw("...e part because most riders don't see any major time improveme...")],
    [style: #raw("Hunterspoint Avenue") should be #raw("Hunterspoint Av"): #raw("...ed with using Penn Station or Hunterspoint Avenue and the 7 train. At a normal ...")],
    [style: an apostrophe should be #raw("’"), not #raw("'"): #raw("...s and ceiling caving in. There's no doubt that cut-and-cover ...")],
    [style: a range should use an en dash, #raw("–"), not a hyphen: #raw("...o limit settlement to only 0.2-0.6 in, with both being in wat...")],
    [style: an apostrophe should be #raw("’"), not #raw("'"): #raw("...ctions, especially as New York's subway trains are quite long...")],
    [style: an apostrophe should be #raw("’"), not #raw("'"): #raw("... St/Lexington Av. Even if that's not possible, however, there...")],
    [style: an apostrophe should be #raw("’"), not #raw("'"): #raw("...rt digging until 2027, and won't reach Lenox Av until 2028. S...")],
    [style: a range should use an en dash, #raw("–"), not a hyphen: #raw("... can be built an average of 60-70 ft deep based on the intern...")],
    [style: an apostrophe should be #raw("’"), not #raw("'"): #raw("Depth isn't the only problem driving up ...")],
    [style: #raw("Second Ave subway") should be #raw("Second Avenue Subway"): #raw("... even by the standards of the Second Ave subway. ")],
    [style: a range should use an en dash, #raw("–"), not a hyphen: #raw("... SAS, that would be around 620-660 ft. In contrast, the short...")],
    [style: a range should use an en dash, #raw("–"), not a hyphen: #raw("...at Broadway around 800 ft (125-150% of train length). While a...")],
    [style: a range should use an en dash, #raw("–"), not a hyphen: #raw("... still far longer than the 620-660 ft that international best...")],
    [style: #raw("6 inches") should be #raw("6 in"): #raw("...its ventilation openings only 6 inches above roadway height, obviati...")],
    [style: #raw("Second Ave subway") should be #raw("Second Avenue Subway"): #raw("...ive, oversize features of the Second Ave subway. The MTA and its contractors ...")],
    [style: an apostrophe should be #raw("’"), not #raw("'"): #raw("... train on the Manhattan Bridge's outdoor approaches, subject ...")],
    [style: a range should use an en dash, #raw("–"), not a hyphen: #raw("...nd have enough room to store 8-10 trainsets. This is quite ex...")],
    [style: an apostrophe should be #raw("’"), not #raw("'"): #raw("...the feasibility study, the MTA's consultants proposed tail tr...")],
    [style: a range should use an en dash, #raw("–"), not a hyphen: #raw("...There, soft costs are about 18-20% of total costs. The rest a...")],
    [style: a range should use an en dash, #raw("–"), not a hyphen: #raw("...rty design costs are usually 7-8%, which is common in Spain, ...")],
    [style: a range should use an en dash, #raw("–"), not a hyphen: #raw("...y, soft costs are quoted as 25-30%, but those include additio...")],
    [style: a range should use an en dash, #raw("–"), not a hyphen: #raw("...he Continental norm, usually 3-5%. If the soft cost share wer...")],
    [style: an apostrophe should be #raw("’"), not #raw("'"): #raw("...7 St. So even if the MTA doesn't wish to reuse the Freedom Tu...")],
    [style: an apostrophe should be #raw("’"), not #raw("'"): #raw("... still simpler and cheaper: it's on publicly owned land, at a...")],
    [the alt text of image #raw("img-6fb0f9c4") says #raw("image"), which a screen reader already says; give the image alt text without it in the doc (right-click, Alt text)],
    [the image #raw("img-44bf278f") is credited to ETA and looks like a chart, but has no #raw("SVG:") line; link the chart's SVG on one under it, so the SVG publishes instead of the raster],
  ),
  hero: [
#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:img-6fb0f9c4.jpg")[#capped_image("print/img-6fb0f9c4.jpg", alt: "Composite image of the MTA’s SAS West St Nicholas Av station diagram and a Grand Central Madison escalator.")],
  caption: [Composite image of the MTA’s #link("https://www.mta.info/document/196361#page=28")[SAS West St Nicholas Av station diagram]#super[#link(<src1>)[\[1\]]] and a Grand Central Madison escalator. \
  #link("https://www.mta.info/document/196361#page=28")[Credit: MTA]#super[#link(<src1>)[\[1\]]], ETA (Blair Lorenzo)],
)
  ],
)

= Addendum

#strong[The following clarifying text was added to “]#link(label("station-depth"))[#strong[Station Depth]]#strong[” on August 21, 2026: ]Note that while various cut-and-cover techniques should be investigated for SAS West stations, using TBMs for tunnels between stations is generally the most cost-effective option and global norm.
Despite their name, deep-bored tunnels need not be that deep under the street, just deep enough to avoid most utilities and the existing stations they cross under.

= The Elephants in the Room

On paper, the #link("https://www.mta.info/document/196361")[MTA’s proposed extension of the Second Avenue Subway (SAS) west across 125th Street]#super[#link(<src2>)[\[2\]]] (SAS West) should be a slam dunk.
It is the right route: a logical extension of SAS Phase 2 underneath the main street of Harlem, through a dense neighborhood full of homes, offices, shops, and entertainment venues.
It is designed to replace buses that, even though they are slower than walking, still carry #link("https://reorientations.medium.com/where-should-nyc-build-brt-8d9dd852fc72#dbaf")[over 25,000 riders per day]#super[#link(<src3>)[\[3\]]].
It will also be the only crosstown rail route north of Midtown, connecting ten different subway lines and Metro-North, speeding a host of trips that are slow and difficult to make today. 

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:sas-west-036-afb00c85.jpg")[#capped_image("print/sas-west-036-afb00c85.jpg", alt: "The SAS West and Phase 2 alignments.")],
  caption: [The SAS West and Phase 2 alignments. \
  #link("https://www.mta.info/document/196361#page=5")[Credit: MTA]#super[#link(<src4>)[\[4\]]]],
)

All these potential benefits, however, are overshadowed by a pair of massive elephants in the room, both of which paint the project in a completely different light. 

The first and hardest to miss of these is the absolutely gargantuan price tag: \$7.7 billion for 1.25 route-miles of subway and three stations.
No matter how you approach it, that number is both astronomical and unjustifiable.
To put it in context, on a per-mile basis, SAS West is projected to be 1.4 times#footnote[(\$7.7 billion / 1.25 miles) \* (1 - 3.5%) / \$2.56 billion/km = 1.44 The figure of \$7.7 billion was deflated by 3.5% from 2027 USD to 2026 USD in line with MTA practice as indicated in the #link("https://future.mta.info/documents/20-YearNeedsAssessment_ReportandAppendix.pdf#page=188")[20 Year Needs Assessment]#super[#link(<src104>)[\[104\]]].
The figure of \$2.56 billion/km is from the #link("https://docs.google.com/spreadsheets/d/16GoHcbW-eVzHUUP_XCWVXS1s_i3ZBnmZh4kvdSX7muU/edit?gid=1828904092#gid=1828904092")[Transit Costs Project]#super[#link(<src105>)[\[105\]]] and is in 2026 USD, inflation-adjusted using CPI.] the inflation-adjusted cost of the Second Ave Subway’s first phase, a project that itself was already #link("https://www.nytimes.com/2017/12/28/nyregion/new-york-subway-construction-costs.html")[by far the most expensive subway line in the world]#super[#link(<src5>)[\[5\]]].
It would clock in at seven times the currently projected per-mile cost of Los Angeles’ new #link("https://www.nbclosangeles.com/news/local/los-angeles-metro-d-line-opening/3888138/")[D Line extension]#super[#link(<src6>)[\[6\]]], a project that itself has suffered badly from the #link("https://transitcosts.com/")[American transit cost explosion]#super[#link(<src7>)[\[7\]]].
To compare to a project across the Atlantic, the #link("https://www.grandparisexpress.fr/benefit-metro-ile-de-france")[Grand Paris Express]#super[#link(<src8>)[\[8\]]] is currently building 125 miles of new rail lines and 68 stations, #link("https://www.herrenknecht.com/en/references/referencesdetail/grand-paris-express/")[90% of it underground]#super[#link(<src9>)[\[9\]]], for \$530 million per mile.
This means that the MTA is currently projecting the 125 St subway to cost 12 times per mile#footnote[(\$7.7 billion / 1.25 miles) / (\$530 million/mile) = 11.7] what Paris has been able to achieve.
This goes far beyond things simply being expensive to build in New York: SAS West will be more than an order of magnitude more expensive than similar metro lines in other cities.

Right behind the price tag lies an equally mammoth issue that not only directly inflates the extension’s cost, but also strikes right at the heart of its utility in the first place: the planned depth of its stations.
The 125 St subway is currently planned to be built with stations between 100 and 130 feet beneath the surface.
According to the #link("https://www.mta.info/document/196361")[MTA’s feasibility study]#super[#link(<src2>)[\[2\]]], one-way escalator rides will take up to five minutes.
An additional ten minutes of round-trip travel time to simply travel between the street and platform will negate a huge amount of the project’s usefulness, especially for crosstown trips.
Just as many travellers today would rather walk than take a painfully slow bus, many will continue to walk rather than take subway trips where descending into the ground and returning to the surface takes more time than the train ride itself.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:sas-west-217.jpg")[#capped_image("print/sas-west-217.jpg", alt: "The proposed design for Broadway station, with transfers to the 1 train. The 100 ft depth of the station and switchback escalators raise escalator transfer times over 5 minutes.")],
  caption: [The proposed design for Broadway station, with transfers to the 1 train. The 100 ft depth of the station and switchback escalators raise escalator transfer times over 5 minutes. \
  #link("https://www.mta.info/document/196361#page=30")[Credit: MTA]#super[#link(<src10>)[\[10\]]]],
)

None of this means that a 125 St subway should not be built.
At a cost more akin to global norms, and with stations that are easy to access, the line would be a major boon to New York City transit.
Indeed, its projected #link("https://www.mta.info/document/196361#page=13")[daily ridership of 163,900]#super[#link(<src11>)[\[11\]]] already surpasses that of the Interborough Express (IBX), which is projected to carry #link("https://www.mta.info/press-release/icymi-governor-hochul-announces-interborough-express-advancing-planning-active-phase#:~:text=ridership%20projections%20to-,160%2C000%20per%20day,-%2C%20up%2050%2C000%20from")[160,000 riders]#super[#link(<src12>)[\[12\]]] across 18 stations.
Thankfully, the 125 St extension is still in its very early phases.
There is still time to step back and reconfigure the project, moving it away from the flawed assumptions of the feasibility study towards something affordable to build and painless to ride.

But accomplishing both goals requires doing something that the MTA has so far failed to do: learn from the mistakes of its two most recent projects, SAS Phase 1 and Grand Central Madison (GCM).
The initial design of the 125 St subway repeats much of what caused costs to skyrocket on those projects.
Current plans double down on stations that are too large and too deep, ignoring the fact that every foot of depth and every cubic foot of material removed from the ground causes prices to rise and also usually makes stations harder to access in the process.
The MTA and its contractors continue to overscope their projects due to overly conservative interpretations of building codes and overlooking solutions pioneered in other cities, resulting in bloated projects full of unneeded spaces and features.
The agency also needs to reconsider its reticence to undertake any kind of surface disruption.
As its #link("https://nypost.com/2012/08/21/blasting-at-2nd-ave-construction-site-blows-out-windows/")[recent projects show]#super[#link(<src13>)[\[13\]]], this approach does #link("https://nypost.com/2011/09/27/second-ave-subway-dust-harmless-says-mta/")[little to quiet neighborhood opposition]#super[#link(<src14>)[\[14\]]] while substantially raising the cost of construction.
Last but not least, while there have been many #link("https://www.mta.info/press-release/icymi-governor-hochul-celebrates-groundbreaking-major-construction-stage-of-second")[proclamations of huge cost savings on projects like SAS Phase 2]#super[#link(<src15>)[\[15\]]], to date none of these have actually reduced the final price tag of the project in question.
If New York is to build the transit it needs, the MTA needs to get serious about bringing their costs in line with global norms.

Stations should be shallower, enabling the stations to be largely dug from street level, reducing costs while easing passenger access.
They should be narrower, avoiding overly wide platforms that are unneeded for sufficient capacity.
They should be shorter, without including office and maintenance spaces in perhaps the most expensive space per cubic foot in the city.
And they should be simpler, eliminating whole buildings just for ventilation and eschewing overly long tracks beyond the end of the line. 

The problem is ultimately not a 125 St subway or investing billions of dollars in New York transit expansion.
These are both things that the region needs.
But New York must get value for its money.
The city and region have massive transit needs, from the installation of elevators to commuter rail electrification to subway extensions to underserved areas and more.
But if New York cannot build a mile of subway and three stations for less than \$7.7 billion, then there is no way the city will ever be able to meet all of its transit needs.

= The Unlearned Lessons of Recent Projects

New York transit has become infamous over the past two decades for projects that overbuild, fall years behind schedule, and finally finish with massively inflated price tags.
Both of the MTA’s last two megaprojects, SAS Phase 1 (today’s Q train from Lexington Av/63 St to 96 St) and GCM (LIRR’s new East Side Access terminal under Grand Central), embody this reality.
Both had been planned for decades, took far longer than anticipated to complete, and cost unheard-of sums far, far above the global norm.
These two projects provide a comprehensive course in what not to do in transit construction.
Unfortunately, the current SAS West plans only continue the mistakes that they pioneered.

No type of construction is more expensive than underground construction.
When it comes to building underground, every cubic foot of excavation increases the bill, and #link("https://transitcosts.com/wp-content/uploads/TCP_Final_Report.pdf#page=209")[every additional foot of depth not only raises the cost]#super[#link(<src16>)[\[16\]]] but forever increases station access time.
As a result, most modern transit construction seeks to reduce the size and depth of stations as much as possible, often even in the face of strong pressure to minimize surface disruption.
So many design decisions require carefully weighing trade-offs, but building a shallower subway isn’t one of them—doing so is cheaper #emph[and] better.

Consider SAS Phase 1, which began construction in 2007 and opened one day shy of 2017.
The line was the culmination of 90 years of subway planning, making real a line that had been on the drawing board since 1929.
But at approximately \$4.5 billion per mile in 2026 dollars, Phase 1 was the most expensive subway in the world, coming in at almost an order of magnitude more to build than the world average.
In part as a result of this cost, what was originally envisioned in 1929 as a six-track mainline running the length of Manhattan—and which was most recently reinvisioned as a line from 63 St to 125 St, the so-called “Second Avenue Stubway”—only made it three stops and two miles to 96 St. Cost escalations during planning and construction even forced further cuts, including #link("http://www.capitalnewyork.com/article/politics/2012/12/6785265/no-seoul-style-platform-doors-new-york-subways-even-new-stations")[eliminating]#super[#link(<src17>)[\[17\]]] #link("https://www.nytimes.com/2007/04/05/nyregion/05doors.html")[platform screen doors from Phase 1]#super[#link(<src18>)[\[18\]]] and #link("https://www.transit.dot.gov/sites/fta.dot.gov/files/2025-10/PMOC-Comprehensive-Monitoring-Report-NY-SAS-08-2025_0.pdf#page=32")[postponing CBTC installation until Phase 2]#super[#link(<src19>)[\[19\]]] at the cost of safety and reliability. 

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:96st_station-52b19425.jpg")[#capped_image("print/96st_station-52b19425.jpg", alt: "The station box of 96 St/2 Av shown on the MTA app. Dark gray is the whole station box, while light gray is the platform length.")],
  caption: [The station box of 96 St/2 Av shown on the MTA app. Dark gray is the whole station box, while light gray is the platform length. \
  #link("https://www.mta.info/guides/apps")[Credit: MTA app]#super[#link(<src20>)[\[20\]]]],
)

#link("https://www.masstransitmag.com/rail/article/12227191/project-update-second-avenue-subway")[Many decisions created this mammoth price tag]#super[#link(<src21>)[\[21\]]], a number of which have a direct impact on plans for a 125 St extension:

- #strong[Station caverns that are far longer than the platform.] Because they require substantial excavation and cannot easily be streamlined by devices like TBMs, stations can easily become the most expensive part of subway construction. That's why, in most projects, stations are kept as small as possible, usually just a little longer than the platform. In SAS Phase 1, however, #link("https://transitcosts.com/wp-content/uploads/NewYork_Case_Study.pdf")[stations ranged from 60% to 160% longer than the platform]#super[#link(<src22>)[\[22\]]]. The vast majority of this extra, incredibly expensive-to-construct space is not open to passengers, but is back-of-house facilities that would be far more cost-effective if placed literally anywhere else but underground.
- #strong[Full-length mezzanines due to an uncommon and overly conservative interpretation of the fire code.] These mezzanines, which are not considered necessary in other countries using the exact same rules, National Fire Prevention Association (NFPA) 130, expanded the amount of excavation required, massively increasing the final project cost.
- #strong[Deep-mined stations purporting to reduce surface impact.] Rather than dig up the entire street to build shallow cut-and-cover stations, for both 72 St and 86 St, only access shafts were built to the surface, while the rest of the station caverns were mined. While this procedure might have promised to reduce surface impacts on paper, it did little to quell neighborhood anger, as #link("https://nypost.com/2011/09/27/second-ave-subway-dust-harmless-says-mta/")[many residents complained]#super[#link(<src14>)[\[14\]]] bitterly about blasting noise, narrowed sidewalks, and construction walls. Construction still required blocks-long on-street staging areas, which for many residents were functionally indistinguishable from a construction pit. It also took longer. Surface impact needs to be measured in both time and area; taking less street space but for longer can be more disruptive overall. If staging areas and construction pits are in practice equally disruptive, then the argument for quicker construction methods becomes even stronger.
- #strong[Long access times because of the station depth]. Each of the stations along SAS Phase 1 requires a several-minute-long escalator trip to reach the platforms or to return to the surface, for stations that are notably shallower than what’s being proposed for 125 St. This is particularly notable at Lexington Av/63 St, a station built in the 1980s but refurbished during the SAS work, and built deep underground due to its proximity to the East River. To reach that station’s Queens-bound platform from the uptown 4/5/6 platform at Lexington Av/59th St (a free out-of-system transfer) takes seven minutes.#footnote[ETA timed the transfer at normal walking speed.] 

The MTA echoed many of these same missteps in GCM, built largely simultaneously with SAS Phase 1.
The original idea for GCM traces back to plans made in the 1950s to allow the LIRR to access the East Side of Manhattan, not just Penn Station.
Final planning on what would become GCM, however, didn't begin until 1999, with construction finally starting in 2006.
GCM's original sin came early on in this process.
While the MTA #link("https://bsky.app/profile/ndhapple.bsky.social/post/3mquejjk7z22f")[initially envisioned the LIRR using Grand Central Terminal (GCT)’s existing lower level]#super[#link(<src23>)[\[23\]]], disagreements between the MTA’s two commuter railroads, combined with a very overconservative analysis of the grade required for tracks to reach the lower level, led the MTA to select a final plan centered on building two massive new caverns 140 ft under GCT.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:img-4b8ff8de.jpg")[#capped_image("print/img-4b8ff8de.jpg", alt: "One of the two massive caverns blasted out of bedrock 140 ft below Grand Central Terminal.")],
  caption: [One of the two massive caverns blasted out of bedrock 140 ft below Grand Central Terminal. \
  #link("https://www.flickr.com/photos/mtaphotos/8475914281/in/album-72157632775809340")[Credit: MTA]#super[#link(<src24>)[\[24\]]]],
)

In no small part because of this complex, deep design, GCM wound up wildly over budget, exploding from #link("https://www.newsday.com/long-island/east-side-access-tour-1.18020231")[\$4.3 to \$11 billion and more than 14 years behind schedule]#super[#link(<src25>)[\[25\]]].
More importantly for the final project, GCM’s depth has significantly impacted its utility to travelers.
The terminal has never lived up to ridership expectations, in large part because #link("https://www.thelirrtoday.com/2026/01/esa-hasnt-reduced-travel-times.html")[most riders don't see any major time improvement from traveling to GCM]#super[#link(<src26>)[\[26\]]] compared with using Penn Station or Hunterspoint Avenue and the 7 train.
At a normal walking pace, it takes 8 minutes to travel from GCM’s lower mezzanine to GCT’s Main Concourse, and 10 minutes to reach the 4/5/6 trains#footnote[This was measured by ETA.].
Given that it only takes around 15 minutes to travel between Penn Station and Grand Central by subway, it’s easy to see why many riders have stuck with their traditional station.

In both projects, massively oversized stations built deep underground caused a massive explosion in costs.
Worse, especially in the case of GCM, the same depth that caused the cost explosion also put a massive dent in the expected savings in travel time, negating much of its benefit for riders.
Too deep stations are unfixable mistakes—while eventually the debt from even massively over-budget projects can be paid off, nothing will magically cause stations to rise towards the surface.
Subpar utility and its reflection in poor ridership will permanently plague misguided projects like it did GCM.
Unless it changes course, the MTA is running headlong into repeating these same expensive mistakes on SAS West.

= The Stations: Too Big and Too Deep

== Station Depth
#label("station-depth")

By far the biggest issue facing the current plans for SAS West is the depth of its stations.
According to current plans, the stations will be built incredibly deep: #link("https://www.mta.info/document/196361#page=26")[120 ft at Lenox Av]#super[#link(<src27>)[\[27\]]], #link("https://www.mta.info/document/196361#page=28")[130 ft at St Nicholas Av]#super[#link(<src1>)[\[1\]]], and #link("https://www.mta.info/document/196361#page=30")[100 ft at Broadway]#super[#link(<src10>)[\[10\]]].
By way of comparison, the deepest SAS Phase 1 stations (72 St and 96 St) are 100 ft deep, and GCM lies 140 ft underground.
Almost inevitably, deeper stations mean higher costs, more complex construction, and larger facilities such as ventilation shafts.
What’s more, to minimize surface disruption, these stations will be mined using the extremely expensive #link("https://www.mta.info/document/196361#page=23")[sequential excavation method (SEM)]#super[#link(<src28>)[\[28\]]].

Excessive depth also creates excessive transfer times to the various subway lines along the route: #link("https://www.mta.info/document/196361#page=26")[3.5 minutes]#super[#link(<src27>)[\[27\]]] at Lenox Av via escalators, #link("https://www.mta.info/document/196361#page=28")[5.1 minutes]#super[#link(<src1>)[\[1\]]] at St Nicholas Av via escalators, and #link("https://www.mta.info/document/196361#page=30")[5.1 minutes]#super[#link(<src10>)[\[10\]]] at Broadway via elevators.
The simplest way to lower the project’s cost and increase its utility is to decrease the station’s depth.
To understand how to achieve that, however, it is important to understand the forces that are encouraging the MTA to consider ever deeper construction.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:sas-west-207.png")[#capped_image("print/sas-west-207.jpg", alt: "The proposed design for St Nicholas Av station, with transfers to the A/B/C/D trains. The 130 ft depth of the station and switchback escalators raise escalator transfer times over 5 minutes.")],
  caption: [The proposed design for St Nicholas Av station, with transfers to the A/B/C/D trains. The 130 ft depth of the station and switchback escalators raise escalator transfer times over 5 minutes. \
  #link("https://www.mta.info/document/196361#page=28")[Credit: MTA]#super[#link(<src1>)[\[1\]]] ],
)

For the non-civil engineers among us, there are three primary causes of station depth:

+ Poor ground conditions
+ Fear of cut-and-cover and surface impacts
+ Impacts to existing lines

On SAS West, poor ground conditions and fear of surface impacts dominate.

=== Ground Conditions

The ground under 125 St is indeed much more difficult to dig into than what was encountered in SAS Phases 1 and 2.
The ground is #link("https://www.mta.info/document/196361#page=16")[“loose sand and gravel, with some softer clay and silt,”]#super[#link(<src29>)[\[29\]]] with groundwater only 10–20 ft deep, unlike the hard Manhattan schist of Phase 1.
What’s more, SAS West would have to tunnel beneath three existing stations, with no existing cut-and-cover tunnels from the 1970s to reuse, unlike Phase 2.

Since the water table is so high, shallow stations will encounter it.
The most watery part of the soil is right at the top of the water table; further down, the water filters out more and more.
Luckily, however, the #link("https://www.governor.ny.gov/sites/default/files/2025-08/Presentation_2025-08-15_SAS2_NOTES_SCRUBBED.pdf#page=24")[variable-density shielded slurry TBMs]#super[#link(<src30>)[\[30\]]] already selected for Phase 2 line the tunnel as they dig, and are perfect for digging tunnels even in the watery, sandy conditions located close to the surface.

By contrast, when it comes to station construction, mining a #link("https://www.mta.info/document/196361#page=23")[sequential excavation method (SEM)]#super[#link(<src28>)[\[28\]]] cavern in loose sand with running water is difficult, with a high risk of the walls and ceiling caving in.
There's no doubt that cut-and-cover construction is harder in wet ground as well, but there are a host of proven technologies that make it possible.
The current plan, however, seems based on an unquestioned assumption that any cut-and-cover method must be avoided.
This forces the station caverns deeper to make SEM construction more feasible.
This is also why the current plans avoid long, diagonal escalators: they are far harder to construct in watery sand, leading instead to vertical cut-and-cover shafts with multiple escalator switchbacks.
Unfortunately, this design only further increases passenger walking distance and travel time.

Modern cut-and-cover construction, commonly referred to as the #link("https://www.konstructia.com/post/how-to-build-an-metro-station-en#:~:text=In%20the%20Milan%20method%2C%20walls,the%20construction%20of%20such%20facilities.")[Milan method]#super[#link(<src31>)[\[31\]]] and pioneered in Milan’s metro, is effective even with a high water table.
It utilizes retaining walls or piles that serve as structural components, keeping the dig site stable while limiting its width to around that of the station box, enabling significantly less surface disruption than the traditional trenched cut-and-cover used to build older portions of the NYC subway.
In high-water table conditions, diaphragm walls are typically used for more #link("https://archive.org/details/slurrywallsasstr0000xant/page/34/mode/2up")[cost-effective prevention of water ingress]#super[#link(<src32>)[\[32\]]].
Trenches for the walls are dug while submerged in a bentonite slurry, which keeps groundwater from penetrating while excavating.
Steel cages are then lowered into the trenches, and concrete is poured in, displacing the bentonite slurry and setting into watertight walls.
Retaining wall construction is typically staged so that at most only one to two lanes of street traffic at a time need to be closed in order to construct an individual retaining wall panel.
These walls permit digging out and constructing the rest of the station within, though pumping is still necessary due to water within and below the dig site.
Once excavation is deep enough, either a temporary or the permanent tunnel roof is erected above the dig site, enabling full use of the street above, while construction continues below.

Note that while various cut-and-cover techniques should be investigated for SAS West stations, using TBMs for tunnels between stations is generally the most cost-effective option and global norm.
Despite their name, deep-bored tunnels need not be that deep under the street, just deep enough to avoid most utilities and the existing stations they cross under.

=== Surface Impacts

The MTA does have recent experience with cut-and-cover stations but has increasingly shied away from them due to the surface impacts.
The 106 St Phase 2 station, #link("https://www.mta.info/document/179396#page=6")[37 ft deep]#super[#link(<src33>)[\[33\]]], will be built cut-and-cover and includes #link("https://www.mta.info/document/131306#page=25")[underpinning nearby buildings]#super[#link(<src34>)[\[34\]]].
At 116 St, only #link("https://www.mta.info/document/179396#page=6")[39 ft deep]#super[#link(<src33>)[\[33\]]], the agency recently opted to build a mezzanine below the existing tunnel, only accessible via off-street elevators.
Instead of digging a short cut-and-cover tunnel that would have allowed for direct stair and escalator access, access to the station will be permanently slow and awkward.
This is puzzling since designers shrank the planned mezzanine, #link("https://www.mta.info/document/75876#page=3")[reducing the need for cut-and-cover]#super[#link(<src35>)[\[35\]]].
And at 125 St/Lexington Av, they deepened the station a #link("https://www.mta.info/document/179396#page=36")[further 20 ft]#super[#link(<src36>)[\[36\]]] to avoid any impacts and any need to underpin existing foundations.
Avoiding cut-and-cover in this manner trades off a perceived reduction in temporary construction-induced noise and traffic for more expensive construction and permanently worse station access.

Cut-and-cover noise impacts can, with the right techniques, be limited.
Construction of Xuefu Hospital station in Shenzhen, China, for example, saw noise impacts #link("https://www.mdpi.com/2075-5309/14/6/1678")[no higher than 83 dB]#super[#link(<src37>)[\[37\]]], with most measurement sites on the edge of the construction site reporting significantly lower values.
This is within the bounds #link("https://www.mta.info/document/22201#page=12")[set in the SAS Phase 1 EIS]#super[#link(<src38>)[\[38\]]] of no higher than 85 dB.
Variations on construction staging methodology can be used to further reduce costs and surface disruption: Kire station in Osaka, for example, used temporary walls composed of steel piles closer to the surface, #link("https://archive.org/details/slurrywallsasstr0000xant/page/658/mode/2up")[permitting diaphragm wall construction to occur underground]#super[#link(<src39>)[\[39\]]] without disrupting traffic and with lower noise impacts.
Diaphragm walls can be constructed with a water table as high as 3 ft below ground level, so the 10–20 ft water table depth at 125 St presents opportunities for combining techniques with carefully controlled noise and traffic impacts.

=== Existing Lines

Moving to cheaper, shallower stations still requires contending with poor ground conditions and potential impacts to existing lines, but even here, the current plans are excessively conservative.
Generally, only around 1.5-2x the diameter of the (in this case, #link("https://www.masstransitmag.com/rail/infrastructure/press-release/55310767/mta-headquarters-governor-hochul-announces-second-avenue-subway-phase-2-moving-forward-with-award-of-tunneling-contract#:~:text=machines%20equipped%20with-,22%2Dfoot,-diamond%2Dstudded%20drill")[22 ft]#super[#link(<src40>)[\[40\]]]) TBM is required between tunneling and the existing stations, far less than what has been proposed.
With underpinning, this separation can be reduced even further to mere feet below existing structures, even in watery sand.#footnote[Underpinning is the reinforcement of existing structures’ foundations.
In some cases a new station’s walls and slabs can themselves be designed to underpin other structures.]

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:SAS_West_-_Tunnel_Profile_-_pg_18.screenshot-af4262b6.png")[#capped_image("print/SAS_West_-_Tunnel_Profile_-_pg_18.screenshot-af4262b6.jpg", alt: "The station and tunnel profile from the feasibility study, calling for significant separation between new and existing stations, increasing transfer times.")],
  caption: [The station and tunnel profile from the feasibility study, calling for significant separation between new and existing stations, increasing transfer times. \
  #link("https://www.mta.info/document/196361#page=18")[Credit: MTA]#super[#link(<src41>)[\[41\]]]],
)

Examples from subways in China’s Yangtze Delta, full of soft and fertile alluvial soils, are helpful comparisons.
Zhongsheng station on Nanjing Metro Line 7 (a busy station with #link("https://mp.weixin.qq.com/s/nJyWc3B0LYJPGPE1Up5iCA")[40,000 daily riders]#super[#link(<src42>)[\[42\]]]) was built cut-and-cover only #link("https://mp.weixin.qq.com/s/4l7RbnS01yLp1p2Zdee_yA#:~:text=%E5%87%80%E8%B7%9D%E4%BB%85-,0.6m,-%EF%BC%8C%E8%80%83%E8%99%91%E6%97%A2%E6%9C%89%E7%AB%99")[2 ft beneath]#super[#link(<src43>)[\[43\]]] the existing Line 10 station in #link("https://mp.weixin.qq.com/s/4l7RbnS01yLp1p2Zdee_yA#:~:text=%E5%9B%BD%E5%86%85%E6%89%BF%E5%8E%8B-,%E5%AF%8C%E6%B0%B4%E7%A0%82%E5%B1%82,-%E4%B8%AD%E9%A6%96%E6%AC%A1%E8%AE%BE%E8%AE%A1")[watery sand]#super[#link(<src44>)[\[44\]]]. #link("https://mp.weixin.qq.com/s/SBoJE69QTtuc8mzZgKiWwQ")[Settlement was limited to 2.9 mm (0.11 in)]#super[#link(<src45>)[\[45\]]] through #link("https://mp.weixin.qq.com/s/E93D6tELgYmRYaiNY6hhAw")[ground freezing]#super[#link(<src46>)[\[46\]]], a #link("https://urbanny.com/project/mta-second-avenue-subway-tunneling-structural-geotechnical/#:~:text=despite%20numerous%20borings.-,Ground%20freezing,-was%20determined%20as")[technique already used in SAS Phase 1]#super[#link(<src47>)[\[47\]]].
For comparison, the #link("https://transitcosts.com/wp-content/uploads/Italian_Case_Study.pdf#page=120")[maximum allowed settlement in historic sections of Rome]#super[#link(<src48>)[\[48\]]], with priceless monuments from Antiquity like the Colosseum, is 3 mm (0.12 in).
Similarly, the city-center Yuyuan Garden station on Shanghai Line 14 was built only #link("https://mp.weixin.qq.com/s/fE7l03P3F4j28NoO6eoegA#:~:text=10%E5%8F%B7%E7%BA%BF%EF%BC%8C-,%E5%9E%82%E7%9B%B4%E8%B7%9D%E7%A6%BB1.2%E7%B1%B3,-%E3%80%82")[4 ft beneath]#super[#link(<src49>)[\[49\]]] Line 10, and Jing’an Temple station on Shanghai Metro Line 14 used #link("https://mp.weixin.qq.com/s/R7QkLaX_Mt3iPXfBini8rw")[rectangular pipe-jacking]#super[#link(<src50>)[\[50\]]] and #link("https://mp.weixin.qq.com/s/R7QkLaX_Mt3iPXfBini8rw#:~:text=%E6%96%B0%E5%9E%8B%E5%87%8F%E6%91%A9-,%E8%A7%A6%E5%8F%98%E6%B3%A5,-%E6%B5%86%E5%92%8C%E7%9B%B8%E5%BA%94")[thixotropic mud]#super[#link(<src51>)[\[51\]]] to #link("https://mp.weixin.qq.com/s/R7QkLaX_Mt3iPXfBini8rw#:~:text=%E6%8E%A7%E5%88%B6%E5%9C%A8%2D-,15%EF%BD%9E5%20mm,-%E3%80%82")[limit settlement to only 0.2-0.6 in]#super[#link(<src52>)[\[52\]]], with both being in watery soft soil and clays.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:img-f5b8dae7.jpg")[#capped_image("print/img-f5b8dae7.jpg", alt: "Cross-section of Zhongsheng station.")],
  caption: [Cross-section of Zhongsheng station. \
  #link("https://mmbiz.qpic.cn/mmbiz_jpg/R3QIfMDE0S8gZDEZoDp8r03hqSf32rQ8sC8poo18ZicPdd2e3RCMhCgKibrXHdwWEibmd29jWrRWxpgE8hf25f9FA/")[Credit: China Railway Sixth Survey and Design Institute Group Co., Ltd.]#super[#link(<src53>)[\[53\]]]],
)

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:img-6a139fa2.png")[#capped_image("print/img-6a139fa2.jpg", alt: "Cross-section of the pipe-jacking at Jing’an Temple station.")],
  caption: [Cross-section of the pipe-jacking at Jing’an Temple station. \
  #link("https://mmbiz.qpic.cn/mmbiz_png/ZHDc6XLp5hBdZC053hhqPT42S3vG38tCIgluQfqJmxdOIARqrQMFiaFWFeX6MNEhx8mibVnB36mrTicQicNA5Jzh0Q/")[Credit: Wu Liecheng et al., Shanghai Tunnel Engineering Co., Ltd.]#super[#link(<src54>)[\[54\]]]],
)

Underpinning to cut station depth does add complexity and risk, but it also massively reduces the cost of the station and drastically shortens transfer times, speeding up trips in perpetuity.
Furthermore, underpinning can be built in combination with short mezzanines directly below existing stations.
This would be especially useful at Lenox Av (2/3), which currently has no mezzanine to facilitate transferring from uptown to downtown (with the proposed design, this would take 7 minutes on escalators).
Conversely, St Nicholas Av (A/B/C/D) already has a mezzanine, so the new SAS station could either reuse it (adding direct stairs and escalators from the SAS platform) or build a new below-mezzanine to help underpin the existing station and ease transfers.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:W125irtjeh-6c3ad309.jpg")[#capped_image("print/W125irtjeh-6c3ad309.jpg", alt: "The existing elevated 125 St/Broadway station with a wide, 172 ft arch.")],
  caption: [The existing elevated 125 St/Broadway station with a wide, 172 ft arch. \
  #link("https://en.wikipedia.org/wiki/125th_Street_%28Manhattan%29#/media/File:W125irtjeh.JPG")[Credit: Jim Henderson]#super[#link(<src55>)[\[55\]]]],
)

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:72nd_Street_IRT_Broadway_013-a5e93aab.jpg")[#capped_image("print/72nd_Street_IRT_Broadway_013-a5e93aab.jpg", alt: "The 72 St headhouse in the Broadway median.")],
  caption: [The 72 St headhouse in the Broadway median. \
  #link("https://en.wikipedia.org/wiki/72nd_Street_station_%28IRT_Broadway%E2%80%93Seventh_Avenue_Line%29#/media/File:72nd_Street_IRT_Broadway_013.JPG")[Credit: Gryffindor]#super[#link(<src56>)[\[56\]]]],
)

Underpinning should be much less of a concern at Broadway (1), as a #link("https://en.wikipedia.org/wiki/125th_Street_station_(IRT_Broadway%E2%80%93Seventh_Avenue_Line)#:~:text=The%20arch%20measures-,172%20feet,-(52%C2%A0m)%20long")[172 ft-wide]#super[#link(<src57>)[\[57\]]] #link("https://www.google.com/maps/@40.8155549,-73.9580419,3a,75y,303.51h,90.96t/data=!3m7!1e1!3m5!1s435DcOmetEdoxLraSju-2Q!2e0!6shttps:%2F%2Fstreetviewpixels-pa.googleapis.com%2Fv1%2Fthumbnail%3Fcb_client%3Dmaps_sv.tactile%26w%3D900%26h%3D600%26pitch%3D-0.9596236859238161%26panoid%3D435DcOmetEdoxLraSju-2Q%26yaw%3D303.5128416340331!7i16384!8i8192!5m1!1e2?entry=ttu&g_ep=EgoyMDI2MDEyMS4wIKXMDSoASAFQAw%3D%3D")[viaduct arch]#super[#link(<src58>)[\[58\]]] spans 125 St, 2–3x the width of the station box.
Here, the MTA could potentially build a mezzanine in a surface headhouse in the median of the street directly above the tracks, as is already seen along Broadway at 72 St and 96 St. This would enable raising the platform and tunnels even further, to only about 15 ft below street level, and would eliminate the need for an expensive, mined crossover cavern to turn trains at the terminal.
It would also speed transfers to the 1 train high above.

Another set of related techniques for building shallow underground tunnels and stations with minimal surface disruption are the cellular arch method (CAM) and the tubular roof construction method (TRCM), both of which have been used in #link("https://m.blog.naver.com/PostView.naver?blogId=krriblog&logNo=220778326895&proxyReferer=https:%2F%2Fwww.google.com%2F&trackingCode=external")[Seoul]#super[#link(<src59>)[\[59\]]] and #link("https://www.issmge.org/uploads/publications/6/20/2014_075.pdf")[Busan]#super[#link(<src60>)[\[60\]]], South Korea and #link("https://www.rocksoil.com/pdf/118_r.pdf")[Milan]#super[#link(<src61>)[\[61\]]], Italy.
These techniques call for digging dozens of small parallel tunnels and filling them with concrete, forming an arch that crews dig out from underneath to build tunnels or stations.
The small diameter of the initial drillings means there is much less risk of ground settlement, and the resulting arch supports the ground above while the rest of the structure is dug out.
Seoul Line 9’s underground Express Bus Terminal station combined CAM and TRCM, allowing construction of an entire station mere feet beneath the existing Line 3 metro station.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:Express_Bus_Terminal_Station_-_Seoul_Line_9_-_Seungho_Kang.png")[#capped_image("print/Express_Bus_Terminal_Station_-_Seoul_Line_9_-_Seungho_Kang.jpg", alt: "Interior of the Express Bus Terminal station on Seoul’s Line 9, which is mere feet beneath an existing metro station.")],
  caption: [Interior of the Express Bus Terminal station on Seoul’s Line 9, which is mere feet beneath an existing metro station. \
  Credit: Seungho Kang, Joint Transit Association],
)

Techniques like these can all be combined depending on exact site specifics.
For example, the Heping South Street Station on Line 3 of the Shenyang, China Metro was constructed in similarly challenging soil conditions with a high water table.
There, engineers mixed traditional cut-and-cover with a #link("https://doi.org/10.1016/j.cscm.2025.e05615")[pipe roof method called SP-TS]#super[#link(<src62>)[\[62\]]], very similar to TRCM, possibly to avoid construction-related disruption at a busy intersection, while largely preserving the cost benefits of cut-and-cover station construction.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:1-s2.0-S2214509525014135-gr2_lrg.png")[#capped_image("print/1-s2.0-S2214509525014135-gr2_lrg.jpg", alt: "Heping South Street station utilized cut-and-cover except for the intersection with Nanba Road, where a pipe roof similar to TRCM was used instead. The station was constructed in a high water table environment with similarly challenging soil conditions as on 125 St. While the source does not explain this design choice, many possible constraints, like cross-traffic on Nanba Road, could motivate avoiding cut-and-cover in the intersection specifically.")],
  caption: [Heping South Street station utilized cut-and-cover except for the intersection with Nanba Road, where a pipe roof similar to TRCM was used instead. The station was constructed in a high water table environment with similarly challenging soil conditions as on 125 St. While the source does not explain this design choice, many possible constraints, like cross-traffic on Nanba Road, could motivate avoiding cut-and-cover in the intersection specifically. \
  #link("https://doi.org/10.1016/j.cscm.2025.e05615")[Credit: Figure 2, Bai et al.. Case Studies in Construction Materials, Volume 23, 2025]#super[#link(<src62>)[\[62\]]]],
)

Some combination of one or all of these methods could be used along SAS West to not only massively reduce cost, but make the stations far more useful once completed.
Different stations along 125 St may well require different construction techniques due to different ground profiles, impacts to existing different ground profiles, impacts to existing stations and buildings, or traffic requirements.
The same holds for individual station sections, especially as New York's subway trains are quite long by international standards.

All this only underlines the need for project designers to be familiar with state-of-the-art construction methods from all over the world.
A one-size-fits-all approach that locks the project into deep SEM stations also locks in eye-watering costs.

There is a pressing time constraint when it comes to depth.
Because SAS West will continue from the end of SAS Phase 2, the depth of the station at Lenox Av (2/3) will ultimately be determined by the depth of the tail tracks of the earlier project.
First and foremost, for all the reasons listed above, all available measures should be taken to reduce the depth of Phase 2’s station at 125 St/Lexington Av. Even if that's not possible, however, there is still time to adjust the tail tracks: SAS 2’s TBMs won’t start digging until 2027, and won't #link("https://www.mta.info/document/196361#page=39")[reach Lenox Av until 2028]#super[#link(<src63>)[\[63\]]].
See #link(label("sas-phase-2-tail-tracks"))[SAS Phase 2 Tail Tracks] for more information on how this can be done.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:Screenshot_2026-07-18_100636-4392a78e.png")[#capped_image("print/Screenshot_2026-07-18_100636-4392a78e.jpg", alt: "A video rendering of the 125 St/Lexington Av station.")],
  caption: [A video rendering of the 125 St/Lexington Av station. \
  #link("https://youtu.be/h6-MVzb58E4?si=rJ-vaBdp1zjrMAAn&t=137")[Credit: MTA]#super[#link(<src64>)[\[64\]]]],
)

Coming closer to the surface would save considerable sums of money for the stations on SAS West: if for example, the stations can be built an average of 60-70 ft deep based on the international precedents, then the cost can follow the #link("https://transitcosts.com/a-better-billion.html")[A Better Billion model]#super[#link(<src65>)[\[65\]]] based on SAS costs, \$770 million per station and a total of \$3.4 billion for SAS West in 2025 prices.

== Station Width

Depth isn't the only problem driving up costs; so is the size of the stations.
The feasibility study assumes station boxes, the basic excavated area a station is built within, to be #link("https://www.mta.info/document/196361#page=24")[75 ft wide]#super[#link(<src66>)[\[66\]]].
This is excessive, even by the standards of the Second Ave subway. 

For example, the station box at #link("https://www.ohla-usa.com/projects/second-avenue-subway-72nd-street-station-fit-out-finishes")[72 St is 64 ft wide]#super[#link(<src67>)[\[67\]]], while the station itself has a 28 ft-wide platform.
Measurements are similar at 86 St and 96 St (which has a 30 ft-wide platform).#footnote[Platform widths at 72 St, 86 St, and 96 St were measured by ETA.]
Even the plans for the very busy transfer station at 125 St/Lexington Av, with connections to the 4/5/6 and Metro-North, will be built inside a 63 ft-wide station box with a #link("https://www.mta.info/document/131306#page=12")[30 ft-wide platform]#super[#link(<src68>)[\[68\]]].
And at 116 St, which will be built within an existing subway tunnel built during the 1970s, the station box will be 59 ft wide with a 25.25 ft-wide platform.
All on its own, narrowing the station on SAS West from 75 ft to the already large 63 ft of Phases 1 and 2 would reduce the amount of required excavation by 16%.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:nyc-mta-116th-station-design-a718beb8.png")[#capped_image("print/nyc-mta-116th-station-design-a718beb8.jpg", alt: "Cross-section of the 116 St station on SAS Phase 2. This is before the June 2025 cost containment measures that switched the mezzanine from above to below the platform.")],
  caption: [Cross-section of the 116 St station on SAS Phase 2. This is before the #link("https://www.mta.info/document/179396")[June 2025 cost containment measures]#super[#link(<src69>)[\[69\]]] that switched the mezzanine from above to below the platform. \
  Credit: MTA, #link("https://www.theurbanist.org/op-ed-how-to-close-sound-transits-35-billion-dollar-gap-without-breaking-the-system/")[via The Urbanist]#super[#link(<src70>)[\[70\]]]],
)

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:sas-2-029-3ec53fb1.jpg")[#capped_image("print/sas-2-029-3ec53fb1.jpg", alt: "A rendering of the 125 St/Lexington Av station on SAS Phase 2. The platform is 30 ft wide and the station box is 63 ft wide.")],
  caption: [A rendering of the 125 St/Lexington Av station on SAS Phase 2. The platform is 30 ft wide and the station box is 63 ft wide. \
  #link("https://www.mta.info/document/114626#page=5")[Credit: MTA]#super[#link(<src71>)[\[71\]]]],
)

Narrowing the station boxes should be a high priority to keep costs reasonable.
One straightforward approach would be to commit to installing platform screen doors (PSDs) from the start.
While PSDs do take up some width on their own, they allow passengers to safely stand up against the platform edge rather than cautiously back from the yellow warning strip.
The end result is that PSDs effectively increase the amount of safely usable platform space, even on a narrower platform.

PSDs come with numerous other benefits as well.
They save lives by preventing falling or being pushed onto the tracks, stopping people from jumping in front of trains, and helping prevent subway surfing.
They massively reduce delays due to unauthorized people and debris on the tracks.
They can also significantly lower station costs by isolating platform air from tunnel air, not only lowering HVAC costs, but simplifying ventilation for fires by creating two separate spaces. 

== Station Length and Mezzanines

One of the largest drivers of cost inflation on SAS Phase 1 was the construction of stations far longer than the trains they serve.
Underground construction is phenomenally expensive, and as a result, international best practice is usually to build stations that are as short as practicable, generally between #link("https://transitcosts.com/wp-content/uploads/TCP_Final_Report.pdf#page=36")[105% and 120% of train length]#super[#link(<src72>)[\[72\]]]#footnote[Odenplan station on the Stockholm City Tunnel is #link("https://transitcosts.com/wp-content/uploads/Sweden_Case_Study.pdf#page=40")[117%]#super[#link(<src106>)[\[106\]]] as long as the longest trains that serve it.].
For the 600 ft trains used on the SAS, that would be around 620-660 ft. In contrast, the shortest station on SAS Phase 1 was 86 St at #link("https://transitcosts.com/wp-content/uploads/TCP_Final_Report.pdf#page=370")[969 ft]#super[#link(<src73>)[\[73\]]] (162% of train length), and 96 St was a mammoth #link("https://transitcosts.com/wp-content/uploads/TCP_Final_Report.pdf#page=370")[1,591 ft]#super[#link(<src73>)[\[73\]]] (265% of train length).
None of this extra space is accessible to passengers.
Instead, as a general rule, most of it is deeply underutilized back-of-house space for MTA employees.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:img-44bf278f.png")[#capped_image("print/img-44bf278f.jpg", alt: "Station length as a percentage of platform length.")],
  caption: [Station length as a percentage of platform length. \
  Credit: ETA],
)

Here, the MTA and its consultants have learned at least a little from the cost explosion of SAS Phase 1—but nowhere near enough.
The stations for SAS Phase 2 are projected to be around #link("https://www.mta.info/document/179396#page=26")[1,000 ft long]#super[#link(<src74>)[\[74\]]] each#footnote[#link("https://www.mta.info/document/179396#page=26")[Page 26]#super[#link(<src74>)[\[74\]]] shows an isometric view of the whole 116 St station within the street grid, while #link("https://www.mta.info/document/179396#page=25")[page 25]#super[#link(<src107>)[\[107\]]] shows a top-down view showing just the platform within the street grid with a scale bar.
Synthesizing the information in the two diagrams, one obtains a station box length of approximately 1,000 ft.].
On SAS West, the station at #link("https://www.mta.info/document/196361#page=25")[Lenox Av]#super[#link(<src75>)[\[75\]]] is planned to be around 750 ft, at #link("https://www.mta.info/document/196361#page=27")[St Nicholas Av]#super[#link(<src76>)[\[76\]]] around 900 ft, and at #link("https://www.mta.info/document/196361#page=29")[Broadway]#super[#link(<src77>)[\[77\]]] around 800 ft (125-150% of train length).
While an improvement, this is still far longer than the 620-660 ft that international best practices would recommend, driving up costs.

Like their Phase 1 counterparts, much of this extra space is planned to be filled by unnecessary back-of-house space.
Because underground construction is so expensive, subterranean back-of-house functions should be minimized.
This can mean locating them in other, less expensive locations, colocating different departments in shared spaces, ensuring that they are as compact as possible, and using the existing space above the platform wherever possible.#footnote[If the stations can be raised and built cut-and-cover as suggested in #link(label("station-depth"))[Station Depth], then a full length mezzanine is much less problematic, as all of it is already dug out anyways.
Back-of-house space can be sited at unused parts of the mezzanine.]
Indeed, as late as the 1980s, this was standard practice for American subway stations.
For instance, the first underground segments on the LA Metro have back-of-house spaces that are shared between departments and sit within station boxes only slightly longer than the platform.
Only in recent years, especially with SAS Phase 1, have station boxes exploded in size, bringing commensurate increases in station cost.

Large surface buildings were a major cost driver on SAS Phase 1 and should not be replicated this time around.
Unfortunately, the current plan for SAS West calls for many such ancillary structures to be built, including at two of the most desirable and expensive corners: the northeast and southeast corners of Lenox Av and 125 St. Each will be long enough to stretch almost halfway to 124 or 126 St. Worse, while the ancillary building proposed at Amsterdam Av for the line’s final station does include an additional exit, the structures on Lenox Av do not, forcing long walks and making the station far less useful than it might otherwise be.

Such surface structures are simply not needed.
Other metro systems around the world, such as Milan Line 4, build ventilation systems inside their stations using surface vents, eliminating land acquisition costs and long-term surface impacts.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:italian-case-study-139.jpg")[#capped_image("print/italian-case-study-139.jpg", alt: "A ventilation and daylight structure from Milan’s M1 line.")],
  caption: [A ventilation and daylight structure from Milan’s M1 line. \
  #link("https://transitcosts.com/wp-content/uploads/Italian_Case_Study.pdf#page=67")[Credit: Transit Costs Report]#super[#link(<src78>)[\[78\]]]],
)

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:img-2a097531.jpg")[#capped_image("print/img-2a097531.jpg", alt: "The nearly 10-story ventilation structure at 69 St and 2 Av on SAS Phase 1.")],
  caption: [The nearly 10-story ventilation structure at 69 St and 2 Av on SAS Phase 1. \
  Credit: ETA, Blair Lorenzo],
)

Indeed, a key element for Seattle’s recent value engineering has been reducing headhouse and ventilation structures.
Early signs from cost-savings measures on the proposed #link("https://www.theurbanist.org/sound-transit-reveals-new-cost-saving-measures-for-west-seattle-link/")[West Seattle Link Extension]#super[#link(<src79>)[\[79\]]] suggest that a series of measures stand to cut \$3 billion from a previously estimated cost of \$8 billion.
At Alaska Junction station, two station headhouses, a vent structure, and a traction and power subsystem structure (TPSS) were consolidated from four buildings to one, reducing the station box to a footprint not much longer than the trains, saving \$190–235 million.
At SODO station, they’ve reduced the size of an overbuilt mezzanine and removed redundant stairs and escalators, saving \$125–160 million. 

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:image-9.png")[#capped_image("print/image-9.jpg", alt: "Sound Transit recently reduced the scope of its proposed Alaska Junction station to a single box just as long as its trains, with no tail tracks, which is projected to save $190–235 million.")],
  caption: [Sound Transit recently reduced the scope of its proposed Alaska Junction station to a single box just as long as its trains, with no tail tracks, which is projected to save \$190–235 million. \
  Credit: Sound Transit, #link("https://www.theurbanist.org/sound-transit-reveals-new-cost-saving-measures-for-west-seattle-link/")[via The Urbanist]#super[#link(<src79>)[\[79\]]]],
)

This is the model that the MTA should follow on SAS West and future projects.
Cutting unnecessary structures and making the remaining ones smaller can save hundreds of millions of dollars at a time—very quickly adding up to major savings.

= Overscoping and Overly Conservative Design

== Fire Code

Beyond the sheer size of the stations, the MTA and its contractors are also overdesigning many elements, provisioning for conditions that are extremely unlikely to happen.
For example, it is #link("https://www.mta.info/document/179396#page=9")[designing all elements of SAS Phase 2]#super[#link(<src80>)[\[80\]]] so that pedestrian flows and queues never exceed LOS (level of service) C—a minor slowdown in free walking speed.
However, the Transportation Research Board generally considers #link("https://onlinepubs.trb.org/onlinepubs/tcrp/docs/tcrp100/Part7.pdf#page=67")[excursions to LOS D]#super[#link(<src81>)[\[81\]]]—a more restricted flow where moving against the current is briefly difficult—to be acceptable during peak times.
The MTA is targeting for all passengers to be able to clear a platform or mezzanine within 30 seconds, which, while certainly nice to have, is overbuilt even for the peak, when some longer waits are acceptable and very common at other stations.
Overdesigns like this can stack over a large project, greatly driving up its final price tag for very little real-world benefit.

It is critical to address the issue of the MTA’s overly conservative interpretation of NFPA 130, the fire code that governs subway stations.
Many other countries interpret it to allow far simpler stations at shallower depths than the MTA has recently built or is currently proposing.
Recently built subways in several other countries where underground rail station designs adhere to NFPA 130 lack full-length mezzanines.
China has heavily used Western and Japanese standards in its rapid development, and its fire code for subway stations follows NFPA 130; Turkey, which has very low construction costs, uses NFPA 130 as well; Spain, long famous for its low construction costs, uses a lightly modified version of NFPA 130.#footnote[The Transit Costs Project conducted extensive interviews with engineers working on subway and commuter rail tunnel construction in Turkey, and some interviews in China and Spain.
For Turkey, this is mentioned in the #link("https://transitcosts.com/wp-content/uploads/Istanbul_Case_Study.pdf#page=72")[Istanbul Case Study]#super[#link(<src108>)[\[108\]]].
Also see #link("http://stations.albertguillaumes.cat/")[diagrams of Spanish metro stations]#super[#link(<src109>)[\[109\]]] created by engineer Albert Guillaumes.]

The most notable example of this interpretation is the MTA’s assertion that expensive, full-length mezzanines are required to meet code.
Recently built subways elsewhere across the world, however, adhere to NFPA 130 without such massive structures.

Another example is above-ground ventilation structures.
As previously discussed, the MTA plans for some stations to have multiple ancillary structures used primarily for ventilation in high-value locations.
However, NFPA 130 permits ventilation openings only 6 inches above roadway height, obviating the need for an above-ground structure and its attendant real estate acquisition costs.
Instead, ventilation fans can be included as part of the station structure or within ventilation shafts, with ventilation grates built in roadway medians or on sidewalk structures.

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:galleria-tratta-centrale.png")[#capped_image("print/galleria-tratta-centrale.jpg", alt: "Milan Metro Line 4 includes ventilation fans within station structures constructed via cut-and-cover.")],
  caption: [Milan Metro Line 4 includes ventilation fans within station structures constructed via cut-and-cover. \
  #link("https://www.metro4milano.it/costruire-una-metropolitana/tecniche-di-costruzione/")[Credit: M4 S.p.A.]#super[#link(<src82>)[\[82\]]]],
)

Ventilation structures may also be greatly reduced in scope.
Indeed, one such structure built for SAS Phase 1 broke and the MTA found that the system worked fine without it, and tried unsuccessfully to ask the FTA to allow a modification to Phase 2 to eliminate the unnecessary structure.#footnote[From an NYU Marron Transit Cost Project interview with a high-ranking MTA employee who has direct knowledge of SAS Phase 1 operations.]

Other cities around the world show that subways can achieve NFPA 130 compliance without many of the massive, oversize features of the Second Ave subway.
The MTA and its contractors should import these global lessons: they allow transit to achieve the same level of safety at a greatly reduced price tag.

== Ruling Grade: The Wrong Place to Scale Back

The SAS West feasibility study indicates that it may be possible to build the station at Broadway more cheaply using cut-and-cover, but still deeper than might otherwise be ideal, because the grade is limited to 3% when climbing from the incredibly deep station at St Nicholas Av. Indeed, the feasibility study claims that a #link("https://www.mta.info/document/196361#page=18")[3% grade]#super[#link(<src41>)[\[41\]]] is the maximum allowed on the New York City subway.

In an age of highly capable electric multiple-unit trains, however, this shallow slope is incredibly conservative.
Indeed, #link("https://www.mta.info/document/172206#page=6")[NYCT’s ruling grade]#super[#link(<src83>)[\[83\]]] (the steepest part of the network) today is 5.5%, which includes the Q train on the Manhattan Bridge's outdoor approaches, subject to rain, deicing fluid, and the elements.
All NYCT trains, except for some soon-to-be-retired work trains, can already manage this 5.5% grade.
Even in 1957, when electric traction technology was more primitive than it is today, the Port Authority was comfortable #link("https://bsky.app/profile/ndhapple.bsky.social/post/3mjaivx2t3k22")[proposing a track connection]#super[#link(<src84>)[\[84\]]] containing a 4.5% grade between the predecessor of the current PATH WTC station and the 6 train near Brooklyn Bridge-City Hall. 

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:img-3230dd0e.png")[#capped_image("print/img-3230dd0e.jpg", alt: "The engineering schematic of the Port Authority’s 1957 plans to connect the now-PATH to the 6.")],
  caption: [The engineering schematic of the Port Authority’s 1957 plans to connect the now-PATH to the 6. \
  Credit: Port Authority, #link("https://bsky.app/profile/ndhapple.bsky.social/post/3mjaivx2t3k22")[via Nolan Hicks]#super[#link(<src84>)[\[84\]]]],
)

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:img-e47b1bdb.png")[#capped_image("print/img-e47b1bdb.jpg", alt: "A cross-section of the Steinway tubes, which carry the 7 under the East River. It shows a 4.6% grade on the Queens side.")],
  caption: [A cross-section of the Steinway tubes, which carry the 7 under the East River. It shows a 4.6% grade on the Queens side. \
  Credit: historic design document, #link("https://www.nycsubway.org/wiki/The_Steinway_Tunnels_(1960)#Ground_Breaking_Finally_Starts")[via David Rogoff (NYCSubway.org)]#super[#link(<src85>)[\[85\]]]],
)

Using NYCT’s actual ruling grade, or at least something far closer, could be a trivial adjustment to make the Broadway station far shallower and thus cheaper than currently planned.

As an example of how such grade requirements can make a huge cost difference, California High-Speed Rail (CAHSR) recently made a similar adjustment.
By updating its #link("https://hsr.ca.gov/wp-content/uploads/2025/08/2025-Project-Update-Report-SUP-FINAL-081925-A11Y.pdf#page=91")[design criteria to allow 4% grades]#super[#link(<src86>)[\[86\]]] (with a 3.5% baseline), up from the original 2.5% (with a 1.25% baseline), CAHSR has #link("https://hsr.ca.gov/wp-content/uploads/2025/08/2025-Project-Update-Report-SUP-FINAL-081925-A11Y.pdf#page=91")[reduced tunneling length]#super[#link(<src86>)[\[86\]]] by a massive 50%, #link("https://hsr.ca.gov/wp-content/uploads/2026/02/2026-HSR-Draft-Business-Plan-02282026.pdf#page=44")[saving ]#super[#link(<src87>)[\[87\]]]#link("https://hsr.ca.gov/wp-content/uploads/2026/02/2026-HSR-Draft-Business-Plan-02282026.pdf#page=44")[#emph[tens of billions ]]#super[#link(<src87>)[\[87\]]]#link("https://hsr.ca.gov/wp-content/uploads/2026/02/2026-HSR-Draft-Business-Plan-02282026.pdf#page=44")[of]#super[#link(<src87>)[\[87\]]]#link("https://hsr.ca.gov/wp-content/uploads/2026/02/2026-HSR-Draft-Business-Plan-02282026.pdf#page=44")[ dollars]#super[#link(<src87>)[\[87\]]].
In NYCT’s case, they only need to follow their current maximum sustained grade to reap these benefits.

== Tail Tracks

=== SAS West Tail Tracks

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:Screenshot_2026-04-27_160823-e68e5d52.png")[#capped_image("print/Screenshot_2026-04-27_160823-e68e5d52.jpg", alt: "The MTA proposed extending tail tracks all the way up 12 Av to 137 St in a board meeting on April 27, 2026.")],
  caption: [The MTA proposed extending tail tracks all the way up 12 Av to 137 St in a board meeting on April 27, 2026. \
  #link("https://www.youtube.com/live/syjWBXSAbyM?t=2940s")[Credit: MTA]#super[#link(<src88>)[\[88\]]]],
)

In the feasibility study, the MTA's consultants proposed #link("https://www.mta.info/document/196361#page=23")[tail tracks]#super[#link(<src28>)[\[28\]]] west of Broadway long enough to #link("https://www.mta.info/document/196361#page=23")[store 6 trainsets]#super[#link(<src28>)[\[28\]]].
In a subsequent board meeting, however, it was proposed to extend these tail tracks all the way up to 12 Av to 137 St. At around 3000 ft, these would travel essentially the same distance as it would take to reach another station, and have enough room to store 8-10 trainsets.
This is quite excessive.

Tail tracks are used for three main purposes: 

+ Overrun protection for incoming trains so that they can enter the station at speed. This only requires about 100 ft of extra track.
+ Layup tracks to immediately reverse trains outside the station. This only requires one train length plus a crossover.
+ Train storage to start up rush hour service or to store disabled or backup trains.

(1) and (2) are critical, and stations lacking these have reduced capacity.
But storage tail tracks (3) are more about trading upfront capital costs for future operating costs.
More storage tail tracks means fewer deadheading trains all the way from Coney Island Yard to start rush hour, and this is why storage tail tracks are commonly used worldwide. 

But tunneling underground storage tracks in Manhattan is very expensive, and so these tail tracks must be subject to a rigorous cost-benefit analysis.
While storage for two trains is reasonable, the MTA should not insist that storage for six trains is required a priori without a cost-benefit analysis.
If tail tracks are built shallow and cheaply, they can be valuable as storage space, but plenty of subway and metro lines run 30 trains per hour (tph) without tail tracks longer than the minimum required for slack protection#footnote[To run around 20 tph, no tail tracks are needed at all.
For example, 8 Av on the L runs 22 tph with zero tail tracks.
Slack protection tail tracks (1) are very short and usually needed for 30+ tph, and reversing tail tracks (2) are not needed for 30+ tph, but very often used.].
Some recent underground extensions within city centers have had shorter tail tracks, used just for overrun purposes; for example, the U5 extension in Berlin has only about one train length’s worth of tail tracks on the western (typically outbound) track.
The elevated Chuo Line (Rapid) in Tokyo has had a #link("https://www.mlit.go.jp/common/001382429.pdf")[peak throughput of 30 tph]#super[#link(<src89>)[\[89\]]], with tail tracks around 90 ft long, a fraction of the length of one train.

Geography complicates matters.
If the MTA desires to store six trainsets past Broadway, this would normally require 1,800 ft of additional TBM-tunneled tracks.
1,800 ft past Broadway, however, is in the Hudson River.
This is impracticable: it would require an even deeper tunnel to travel under the water, with steep grades that would complicate train storage, not to mention the cost of an underwater tunnel that would face water intrusion and the need for under-river ventilation.
This is most likely why the MTA and its contractors are exploring tail tracks that curve north or south.
This still presents more issues: if the MTA does not want to store trains on a curve, the tail tracks would have to reach further (hence being technically long enough for eight trainsets).
All of this, however, means even more costly boring and excavation for very little if any utility.

As they have done with the stations, it seems like the MTA is once again choosing the politically easy but expensive way out.
If the Broadway station is raised, they could cut-and-cover the station and its tail tracks together, with cut-and-cover allowing for a more length-efficient three- or four-track storage area.
This is even noted as an alternative in the feasibility study, but the MTA board meeting shows they are favoring the more expensive, lengthy option.

If the MTA is insistent on more storage tracks, there is another much cheaper, much more expansive option that could be reviewed if necessary: the Freedom Tunnel, which is owned by Amtrak but has space for more tracks than it needs.
For more details on possible Freedom Tunnel tail track configurations, see #link(label("appendix-a-freedom-tunnel"))[Appendix A].

=== SAS Phase 2 Tail Tracks
#label("sas-phase-2-tail-tracks")

The MTA would also be well served to not build any storage tail tracks for Phase 2, or build them on a sufficient grade.
Currently, they intend to have the Phase 2 tail tracks run all the way from Lexington Av to Lenox Av to store six trainsets.
Normally, this means the tracks must be kept flat in order to safely store parked trains, which forces the Lenox Av station to be extremely deep as well.
It is likely too late to raise the depth of the Lexington Av station, which is 120 ft deep (it may be possible to reverse the extra lowered 20 ft, but unlikely anything further at this stage).

Since the MTA now intends to keep tunneling the TBMs to Broadway in one go, it would be best to build a steep grade between Lexington Av and Lenox Av to substantially raise the Lenox Av station, making it cheaper and faster to access.
The MTA would still be able to reverse trains on these steep tracks.
And it could store them on the steep tracks as well,#footnote[NYCT rolling stock can be #link("https://transitinnovation.org/wp-content/uploads/2019/12/R211%20Tech%20Spec.pdf#page=50")[parked indefinitely on a 5.6% grade]#super[#link(<src110>)[\[110\]]], as specified in the #link("https://transitinnovation.org/wp-content/uploads/2019/12/R211%20Tech%20Spec.pdf")[R211 Technical Specifications]#super[#link(<src111>)[\[111\]]].] even if it’s not ideal.
By combining Phase 2 and SAS West, however, tail tracks will soon be ready once SAS West is complete, hopefully just a few years later.
Moreover, construction of the Lenox Av station will likely require temporarily closing some of those tail tracks during construction anyway.

= Procurement

A huge amount of the SAS West costs comes from soft costs.
Soft costs are generally defined as those attributable to design, planning, project management, land acquisition, and contingency, as opposed to hard costs, which are the physical infrastructure costs.
For SAS West, #link("https://www.mta.info/document/196361#page=36")[soft costs]#super[#link(<src90>)[\[90\]]] are a whopping #link("https://www.mta.info/document/196361#page=36")[43%]#super[#link(<src90>)[\[90\]]] of total costs.
By contrast, Phase 2 soft costs are projected to be #link("https://media.discordapp.net/attachments/1299887947335602177/1465474065421828273/Screenshot_2026-01-26_at_5.23.25_PM.png?ex=69793c94&is=6977eb14&hm=09f30fcd5aa50cbdcea00cf5c1c9586fe26c6d454275dbd35942a7febdac7a58")[38%]#super[#link(<src91>)[\[91\]]] and Phase 1 soft costs were only #link("https://transitcosts.com/transit-costs-study-final-report/#:~:text=Subway%2C%20it%20was-,21%25,-.%20Moreover%2C%20this%20is")[17%]#super[#link(<src92>)[\[92\]]]#footnote[Reported as #link("https://transitcosts.com/transit-costs-study-final-report/#:~:text=Subway%2C%20it%20was-,21%25,-.%20Moreover%2C%20this%20is")[21% of the hard costs]#super[#link(<src92>)[\[92\]]], which maps to 17% of the total cost.
21% \* 100/(100 + 21) = 17%.].
Simply reducing SAS West’s soft cost percentage to that of Phase 1 would save \$1.4 billion.#footnote[Projected cost of \$7.7 billion \* (1.17/1.43) = \$6.3 billion, or a \$1.4 billion savings.]

Internationally, this is an absurd figure.
The most detailed breakdowns between hard and soft costs are available in Italy.
There, soft costs are about 18-20% of total costs.#footnote[Italian definitions of soft costs include VAT and cost escalation, which should be proportionately allocated between hard and soft costs.]
The rest are hard costs: tunneling, systems, station digs, and fittings.
Third-party design costs are usually 7-8%, which is common in Spain, France, and Sweden. #link("https://transitcosts.com/wp-content/uploads/Istanbul_Case_Study.pdf")[In Turkey, soft costs are quoted as 25-30%]#super[#link(<src93>)[\[93\]]], but those include additional finance charges, and third-party design costs are actually lower than the Continental norm, usually 3-5%.
If the soft cost share were reduced from 43% to 19%, without changing the hard cost, it would reduce the total cost of SAS West by 29%.#footnote[1 - (1 - 43%)/(1 - 19%) = 29%.]

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:project_cost_comparison.svg")[#capped_image("print/project_cost_comparison.svg", alt: "A bar graph comparing SAS West anticipated hard and soft costs versus global hard and soft costs.")],
  caption: [A bar graph comparing SAS West anticipated hard and soft costs versus global hard and soft costs. \
  Credit: ETA],
)

A significant chunk of this comes from guidelines by the Federal Transit Administration (FTA), which recommend a whopping #link("https://www.transit.dot.gov/sites/fta.dot.gov/files/2022-05/OP40-Risk-Contingency-Review-Mar-2022.pdf#page=62")[40% contingency]#super[#link(<src94>)[\[94\]]] at this stage in the project (15% design#footnote[Even strictly following the FTA guidelines, advancing to 60% design would lower the contingency to 26%, saving \$770 million.]).
Projects essentially always spend their contingency funds, as the money has already been allocated.
For SAS, this problem has only compounded over time, as the SAS West contingency is calculated from previous phases, which already included contingency themselves, instead of their projected hard costs.

It is particularly important to avoid comparison to the soft cost percentage of projects that underwent extensive value engineering late in the process, such as SAS Phase 2, which announced a #link("https://www.mta.info/document/167606#page=33")[shrinking of its station footprint]#super[#link(<src95>)[\[95\]]] in late 2023 with an attendant #link("https://nypost.com/2023/12/08/metro/mta-needs-extra-1b-for-non-pedestrian-expansions-as-drivers-face-congestion-fee/")[cost saving of \$1 billion]#super[#link(<src96>)[\[96\]]].
A late redesign saves hard costs since the larger station does not need to be built, but does not save soft costs since it was already designed and engineered, and may even incur a slight increase in soft costs because they repeat some design and engineering work.
It is always better to design a project to minimize cost from the start, rather than reengineering it later to cut costs.

For the same reason, while the aforementioned West Seattle Link is an example of a US project saving costs through value engineering, it, too, is a late redesign.
This means that while the project will save money on hard costs, soft costs will still be unhealthily high.
Far larger savings are possible if the redesigns are done early, without any further work done on how to construct stations that are too big and too deep.
SAS West has only completed a feasibility study so far, meaning it is still very early in the design.
Changes now can still avoid most of the soft cost waste.
But it is imperative to act quickly: environmental review and preliminary design are already set to commence this year, meaning there is not much time before soft costs start piling up.

= Conclusion

Continuing the Second Avenue Subway west across 125 St should be a major victory worth celebrating, and indeed, by any measure it will be a well-used project.
Its combination of extreme cost and extreme depth, however, simply cannot be justified.
Its extreme cost not only makes the project difficult to fund, but sets a baseline that makes any sort of further transit expansion in New York much more difficult.
Its extreme depth not only contributes to those gargantuan costs, but as was seen with Grand Central Madison, threatens the usability of the entire project, forever condemning riders to long trips to and from the surface.
Perhaps this might be acceptable if there were no other options, but as outlined above, there are plenty of internationally proven examples of ways to build SAS West in a more cost-effective and usable manner.

That said, it is not too late for SAS West.
It is still early in the engineering process, and there is still time to design the project to be shallow and affordable.
To do so, the MTA would do well to learn the lesson of SAS Phase 1 and GCM.
Depth is not a panacea for avoiding complaints of disruption.
Long travel times can depress ridership, and high costs greatly impact the amount that can be built.

The current status quo in New York is unsustainable.
Transit construction costs continue to rise, turning even modest extensions into unaffordable megaprojects.
As current political events show, there may not always be a source of federal dollars to fund projects that cost many times the international norm.
But even in flush times, it is imperative that transit leaders strive to gain the maximum value they can for the New York region.
Making projects affordable does not mean less money for the region; it means being able to build far more with what the region obtains.
New York needs to learn from its international peers and reform the way it builds transit.
Otherwise, it will simply become impossible for the region to build the transit infrastructure that it needs, and provide the transit its residents deserve.

= Appendix

== Appendix A: Freedom Tunnel
#label("appendix-a-freedom-tunnel")

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:img-d4734d4b.jpg")[#capped_image("print/img-d4734d4b.jpg", alt: "Inside the Freedom Tunnel, showing room for 4 tracks.")],
  caption: [A photo inside the Freedom Tunnel, showing room for 4 tracks. \
  #link("https://www.flickr.com/photos/loganhicks/4490800374/in/photostream/")[Credit: Logan Hicks]#super[#link(<src97>)[\[97\]]]],
)

The Freedom Tunnel was formerly the 4-track, at-grade West Side Line used by freight, which was then capped by Riverside Park.
It now contains only 2 tracks, which are used by Amtrak’s Empire Service, and #link("https://www.mta.info/press-release/icymi-governor-hochul-proposes-major-investment-hudson-valley-rail-service-part-of")[potentially Metro-North’s Penn Station Access West in the future]#super[#link(<src98>)[\[98\]]].
This leaves room for 2 additional tracks that could be used as a linear yard for the Q, essentially just extremely long tail tracks.
At 2.6 miles long, this is long enough for around 40 trainsets, more than enough to store all #link("https://bqrail.substack.com/api/v1/file/e01c0e72-8526-4748-879c-5ac271ca3c06.pdf#page=46")[33 trainsets projected to be required for the Q]#super[#link(<src99>)[\[99\]]] after Phase 2.
For an MTA that is in desperate need of more storage space,#footnote[The MTA does not have enough yard storage for all of its trains, so must run some trains 24/7.
They also currently have to store trains on the express tracks on Queens Blvd while there is ongoing CBTC work on QBL East because there is not enough room in Jamaica Yard, preventing express service at night.] this could be a golden opportunity.

The MTA may be hesitant to work with Amtrak, who owns the Freedom Tunnel, after their numerous fights over Penn Station Access (PSA) and the New Haven Line.
However, the IBX will run alongside an active freight line, part of which is even owned by CSX.
If they can manage corridor sharing for the IBX, they should be able to for the Freedom Tunnel as well.

The ~1400 ft between the north end of the Freedom Tunnel and 129 St is at-grade, making this an easy site for a portal and TBM extraction pit.
It also contains an off-ramp from the Henry Hudson Pkwy, but luckily the off-ramp is about to be closed, presenting a perfect opportunity.

Between Broadway and the 129 St highway off-ramp is only ~1000 ft long, three times shorter than the MTA’s proposed tail tracks all the way to 137 St. So even if the MTA doesn't wish to reuse the Freedom Tunnel, a southern route is probably still simpler and cheaper: it's on publicly owned land, at a higher elevation with a lower flood risk, not under the landmarked Riverside Viaduct, and could be built cut-and-cover or at-grade for those ~1400 intermediary ft.

== Appendix B: Endless Escalators, or High-Speed Elevator Stations?

If the MTA does not sufficiently reduce station depth, they could embrace elevator stations where capacity permits, as they’re already doing at 116 St in SAS Phase 2.
The current design for 116 St is elevator-only between the street and a #link("https://www.mta.info/document/179396#page=20")[56 ft-deep]#super[#link(<src100>)[\[100\]]] below-platform mezzanine; stairs will be for emergencies only.
While this is a mistake at 116 St because the platforms are only #link("https://www.mta.info/document/179396#page=6")[39 ft deep]#super[#link(<src33>)[\[33\]]], adding travel time and complexity unnecessarily, elevators make sense for deeper stations where they speed rather than slow the time to reach the platform.

The proposed SAS West stations are over twice as deep as 116 St, and yet the MTA is proposing huge and expensive shafts of escalator switchbacks that would take #link("https://www.mta.info/document/196361#page=28")[over 5 minutes]#super[#link(<src1>)[\[1\]]] to reach the platform.
Transfer volumes will be greater than at 116 St, but that just means more and larger elevators would be needed, like at the busy 168 St station.
Elevators, in contrast with the proposed escalators, only take #link("https://www.mta.info/document/196361#page=26")[1.6]#super[#link(<src27>)[\[27\]]] to #link("https://www.mta.info/document/196361#page=28")[2.1 minutes]#super[#link(<src1>)[\[1\]]] for transfers in the feasibility study, and even faster elevators can be used.
At the 236 ft-deep Édouard-Montpetit REM station in Montreal, high-speed elevators traverse 198 ft to the Blue Line in #link("https://londonreconnections.com/rem-part-deux-montreals-new-automated-metro-expands/#:~:text=depth%20in%20only-,19%20seconds,-from%20door%20closing")[19 seconds]#super[#link(<src101>)[\[101\]]], door closing to door opening.
Furthermore, while this station is not truly elevator-only, the stairs are only for emergency use, similar to 116 St. The elevators are a means of egress in a fire, and the station is NFPA 130-compliant.#footnote[Baseline NFPA 130 standards allow for elevators to comprise only up to 50% of required emergency egress capacity from the platform to a point of safety.
Modern stations like REM’s Édouard-Montpetit, often use elevators for all or nearly all the egress capacity from a point of safety to the street.
See section 5.3 of NFPA 130: #link("https://link.nfpa.org/free-access/publications/130/2026")[https://link.nfpa.org/free-access/publications/130/2026]#super[#link(<src112>)[\[112\]]]]

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:1000024411-0fb4cdcf.jpg")[#capped_image("print/1000024411-0fb4cdcf.jpg", alt: "A rendering of the short below-mezzanine and elevator-only entrance to the 116 St station on SAS Phase 2.")],
  caption: [A rendering of the short below-mezzanine and elevator-only entrance to the 116 St station on SAS Phase 2. \
  #link("https://pedestrianobservations.com/wp-content/uploads/2025/06/1000024411.jpg")[Credit: MTA]#super[#link(<src102>)[\[102\]]]],
)

#figure(
  link("https://effective-transit-alliance.github.io/eta-publish/reports/digging-out-deep-hole-sas-west/#/media/File:diagram-station-edouard-montpetit-REM-ed748d24.png")[#capped_image("print/diagram-station-edouard-montpetit-REM-ed748d24.jpg", alt: "A station diagram of Montreal’s Édouard-Montpetit station, showing the elevator-only interchange between the Blue Line and REM.")],
  caption: [A station diagram of Montreal’s Édouard-Montpetit station, showing the elevator-only interchange between the Blue Line and REM. \
  #link("https://londonreconnections.com/content/images/2026/01/diagram-station-edouard-montpetit-REM.png")[Credit: CDPQ Infra]#super[#link(<src103>)[\[103\]]]],
)

= Sources

#[
#set par(justify: false)
#set text(hyphenate: false)
+ (archived #link("https://web.archive.org/web/20260518003215id_/https://www.mta.info/document/196361#page=28")[May 18, 2026]) #link("https://www.mta.info/document/196361#page=28")[#box[mta.info/document/196361\#page=]#box[28]] <src1>
+ (archived #link("https://web.archive.org/web/20260518003215/https://www.mta.info/document/196361")[May 18, 2026]) #link("https://www.mta.info/document/196361")[mta.info/document/196361] <src2>
+ (archived #link("https://web.archive.org/web/20251009140800/https://reorientations.medium.com/where-should-nyc-build-brt-8d9dd852fc72#dbaf")[Oct 9, 2025]) #link("https://reorientations.medium.com/where-should-nyc-build-brt-8d9dd852fc72#dbaf")[reorientations.medium.com/where-should-nyc-build-brt-8d9dd852fc72\#dbaf] <src3>
+ (archived #link("https://web.archive.org/web/20260518003215id_/https://www.mta.info/document/196361#page=5")[May 18, 2026]) #link("https://www.mta.info/document/196361#page=5")[#box[mta.info/document/196361\#page=]#box[5]] <src4>
+ (archived #link("https://web.archive.org/web/20260101035028/https://www.nytimes.com/2017/12/28/nyregion/new-york-subway-construction-costs.html")[Jan 1, 2026]) #link("https://www.nytimes.com/2017/12/28/nyregion/new-york-subway-construction-costs.html")[nytimes.com/2017/12/28/nyregion/new-york-subway-construction-costs.html] <src5>
+ (archived #link("https://web.archive.org/web/20260510213240/https://www.nbclosangeles.com/news/local/los-angeles-metro-d-line-opening/3888138/")[May 10, 2026]) #link("https://www.nbclosangeles.com/news/local/los-angeles-metro-d-line-opening/3888138/")[nbclosangeles.com/news/local/los-angeles-metro-d-line-opening/3888138/] <src6>
+ (archived #link("https://web.archive.org/web/20260908151059/https://transitcosts.com/")[Sep 8, 2026]) #link("https://transitcosts.com/")[transitcosts.com/] <src7>
+ (archived #link("https://web.archive.org/web/20260902074507/https://www.grandparisexpress.fr/benefit-metro-ile-de-france")[Sep 2, 2026]) #link("https://www.grandparisexpress.fr/benefit-metro-ile-de-france")[grandparisexpress.fr/benefit-metro-ile-de-france] <src8>
+ (archived #link("https://web.archive.org/web/20260313051852/https://www.herrenknecht.com/en/references/referencesdetail/grand-paris-express/")[Mar 13, 2026]) #link("https://www.herrenknecht.com/en/references/referencesdetail/grand-paris-express/")[herrenknecht.com/en/references/referencesdetail/grand-paris-express/] <src9>
+ (archived #link("https://web.archive.org/web/20260518003215id_/https://www.mta.info/document/196361#page=30")[May 18, 2026]) #link("https://www.mta.info/document/196361#page=30")[#box[mta.info/document/196361\#page=]#box[30]] <src10>
+ (archived #link("https://web.archive.org/web/20260518003215id_/https://www.mta.info/document/196361#page=13")[May 18, 2026]) #link("https://www.mta.info/document/196361#page=13")[#box[mta.info/document/196361\#page=]#box[13]] <src11>
+ (archived #link("https://web.archive.org/web/20260518022508/https://www.mta.info/press-release/icymi-governor-hochul-announces-interborough-express-advancing-planning-active-phase#:~:text=ridership%20projections%20to-,160%2C000%20per%20day,-%2C%20up%2050%2C000%20from")[May 18, 2026]) #link("https://www.mta.info/press-release/icymi-governor-hochul-announces-interborough-express-advancing-planning-active-phase#:~:text=ridership%20projections%20to-,160%2C000%20per%20day,-%2C%20up%2050%2C000%20from")[mta.info/press-release/icymi-governor-hochul-announces-interborough-express-advancing-planning-active-phase] <src12>
+ (archived #link("https://web.archive.org/web/20250814190306/https://nypost.com/2012/08/21/blasting-at-2nd-ave-construction-site-blows-out-windows/")[Aug 14, 2025]) #link("https://nypost.com/2012/08/21/blasting-at-2nd-ave-construction-site-blows-out-windows/")[nypost.com/2012/08/21/blasting-at-2nd-ave-construction-site-blows-out-windows/] <src13>
+ (archived #link("https://web.archive.org/web/20230602031434/https://nypost.com/2011/09/27/second-ave-subway-dust-harmless-says-mta/")[Jun 2, 2023]) #link("https://nypost.com/2011/09/27/second-ave-subway-dust-harmless-says-mta/")[nypost.com/2011/09/27/second-ave-subway-dust-harmless-says-mta/] <src14>
+ (archived #link("https://web.archive.org/web/20260823142913/https://www.mta.info/press-release/icymi-governor-hochul-celebrates-groundbreaking-major-construction-stage-of-second")[Aug 23, 2026]) #link("https://www.mta.info/press-release/icymi-governor-hochul-celebrates-groundbreaking-major-construction-stage-of-second")[mta.info/press-release/icymi-governor-hochul-celebrates-groundbreaking-major-construction-stage-of-second] <src15>
+ (archived #link("https://web.archive.org/web/20260930025658id_/https://transitcosts.com/wp-content/uploads/TCP_Final_Report.pdf#page=209")[Sep 30, 2026]) #link("https://transitcosts.com/wp-content/uploads/TCP_Final_Report.pdf#page=209")[#box[transitcosts.com/wp-content/uploads/TCP\_Final\_Report.pdf\#page=]#box[209]] <src16>
+ (archived #link("https://web.archive.org/web/20130201032329/http://www.capitalnewyork.com/article/politics/2012/12/6785265/no-seoul-style-platform-doors-new-york-subways-even-new-stations")[Feb 1, 2013]) #link("http://www.capitalnewyork.com/article/politics/2012/12/6785265/no-seoul-style-platform-doors-new-york-subways-even-new-stations")[capitalnewyork.com/article/politics/2012/12/6785265/no-seoul-style-platform-doors-new-york-subways-even-new-stations] <src17>
+ (archived #link("https://web.archive.org/web/20250913233028/https://www.nytimes.com/2007/04/05/nyregion/05doors.html")[Sep 13, 2025]) #link("https://www.nytimes.com/2007/04/05/nyregion/05doors.html")[nytimes.com/2007/04/05/nyregion/05doors.html] <src18>
+ (archived #link("https://web.archive.org/web/20260905012114id_/https://www.transit.dot.gov/sites/fta.dot.gov/files/2025-10/PMOC-Comprehensive-Monitoring-Report-NY-SAS-08-2025_0.pdf#page=32")[Sep 5, 2026]) #link("https://www.transit.dot.gov/sites/fta.dot.gov/files/2025-10/PMOC-Comprehensive-Monitoring-Report-NY-SAS-08-2025_0.pdf#page=32")[#box[transit.dot.gov/sites/fta.dot.gov/files/2025-10/PMOC-Comprehensive-Monitoring-Report-NY-SAS-08-2025\_0.pdf\#page=]#box[32]] <src19>
+ (archived #link("https://web.archive.org/web/20260904202430/https://www.mta.info/guides/apps")[Sep 4, 2026]) #link("https://www.mta.info/guides/apps")[mta.info/guides/apps] <src20>
+ (archived #link("https://web.archive.org/web/20260720233710/https://www.masstransitmag.com/rail/article/12227191/project-update-second-avenue-subway")[Jul 20, 2026]) #link("https://www.masstransitmag.com/rail/article/12227191/project-update-second-avenue-subway")[masstransitmag.com/rail/article/12227191/project-update-second-avenue-subway] <src21>
+ (archived #link("https://web.archive.org/web/20260617222645/https://transitcosts.com/wp-content/uploads/NewYork_Case_Study.pdf")[Jun 17, 2026]) #link("https://transitcosts.com/wp-content/uploads/NewYork_Case_Study.pdf")[transitcosts.com/wp-content/uploads/NewYork\_Case\_Study.pdf] <src22>
+ (archived #link("https://web.archive.org/web/20260905150034/https://bsky.app/profile/ndhapple.bsky.social/post/3mquejjk7z22f")[Sep 5, 2026]) #link("https://bsky.app/profile/ndhapple.bsky.social/post/3mquejjk7z22f")[bsky.app/profile/ndhapple.bsky.social/post/3mquejjk7z22f] <src23>
+ (archived #link("https://web.archive.org/web/20261009033711/https://www.flickr.com/photos/mtaphotos/8475914281/in/album-72157632775809340")[Oct 9, 2026]) #link("https://www.flickr.com/photos/mtaphotos/8475914281/in/album-72157632775809340")[flickr.com/photos/mtaphotos/8475914281/in/album-72157632775809340] <src24>
+ (archived #link("https://web.archive.org/web/20180415065109/https://www.newsday.com/long-island/east-side-access-tour-1.18020231")[Apr 15, 2018]) #link("https://www.newsday.com/long-island/east-side-access-tour-1.18020231")[newsday.com/long-island/east-side-access-tour-1.18020231] <src25>
+ (archived #link("https://web.archive.org/web/20260818173700/https://www.thelirrtoday.com/2026/01/esa-hasnt-reduced-travel-times.html")[Aug 18, 2026]) #link("https://www.thelirrtoday.com/2026/01/esa-hasnt-reduced-travel-times.html")[thelirrtoday.com/2026/01/esa-hasnt-reduced-travel-times.html] <src26>
+ (archived #link("https://web.archive.org/web/20260518003215id_/https://www.mta.info/document/196361#page=26")[May 18, 2026]) #link("https://www.mta.info/document/196361#page=26")[#box[mta.info/document/196361\#page=]#box[26]] <src27>
+ (archived #link("https://web.archive.org/web/20260518003215id_/https://www.mta.info/document/196361#page=23")[May 18, 2026]) #link("https://www.mta.info/document/196361#page=23")[#box[mta.info/document/196361\#page=]#box[23]] <src28>
+ (archived #link("https://web.archive.org/web/20260518003215id_/https://www.mta.info/document/196361#page=16")[May 18, 2026]) #link("https://www.mta.info/document/196361#page=16")[#box[mta.info/document/196361\#page=]#box[16]] <src29>
+ (archived #link("https://web.archive.org/web/20260110174553id_/https://www.governor.ny.gov/sites/default/files/2025-08/Presentation_2025-08-15_SAS2_NOTES_SCRUBBED.pdf#page=24")[Jan 10, 2026]) #link("https://www.governor.ny.gov/sites/default/files/2025-08/Presentation_2025-08-15_SAS2_NOTES_SCRUBBED.pdf#page=24")[#box[governor.ny.gov/sites/default/files/2025-08/Presentation\_2025-08-15\_SAS2\_NOTES\_SCRUBBED.pdf\#page=]#box[24]] <src30>
+ (archived #link("https://web.archive.org/web/20260901213121/https://www.konstructia.com/post/how-to-build-an-metro-station-en#:~:text=In%20the%20Milan%20method%2C%20walls,the%20construction%20of%20such%20facilities.")[Sep 1, 2026]) #link("https://www.konstructia.com/post/how-to-build-an-metro-station-en#:~:text=In%20the%20Milan%20method%2C%20walls,the%20construction%20of%20such%20facilities.")[konstructia.com/post/how-to-build-an-metro-station-en] <src31>
+ (archived #link("https://archive.org/details/slurrywallsasstr0000xant/page/34/mode/2up")[May 4, 2023]) #link("https://archive.org/details/slurrywallsasstr0000xant/page/34/mode/2up")[archive.org/details/slurrywallsasstr0000xant/page/34/mode/2up] <src32>
+ (archived #link("https://web.archive.org/web/20260518003244id_/https://www.mta.info/document/179396#page=6")[May 18, 2026]) #link("https://www.mta.info/document/179396#page=6")[#box[mta.info/document/179396\#page=]#box[6]] <src33>
+ (archived #link("https://web.archive.org/web/20260821134859id_/https://www.mta.info/document/131306#page=25")[Aug 21, 2026]) #link("https://www.mta.info/document/131306#page=25")[#box[mta.info/document/131306\#page=]#box[25]] <src34>
+ (archived #link("https://web.archive.org/web/20250930012103id_/https://www.mta.info/document/75876#page=3")[Sep 30, 2025]) #link("https://www.mta.info/document/75876#page=3")[#box[mta.info/document/75876\#page=]#box[3]] <src35>
+ (archived #link("https://web.archive.org/web/20260518003244id_/https://www.mta.info/document/179396#page=36")[May 18, 2026]) #link("https://www.mta.info/document/179396#page=36")[#box[mta.info/document/179396\#page=]#box[36]] <src36>
+ (archived #link("https://web.archive.org/web/20240606142321/https://www.mdpi.com/2075-5309/14/6/1678")[Jun 6, 2024]) #link("https://www.mdpi.com/2075-5309/14/6/1678")[mdpi.com/2075-5309/14/6/1678] <src37>
+ (archived #link("https://web.archive.org/web/20251231130623id_/https://www.mta.info/document/22201#page=12")[Dec 31, 2025]) #link("https://www.mta.info/document/22201#page=12")[#box[mta.info/document/22201\#page=]#box[12]] <src38>
+ (archived #link("https://archive.org/details/slurrywallsasstr0000xant/page/658/mode/2up")[May 4, 2023]) #link("https://archive.org/details/slurrywallsasstr0000xant/page/658/mode/2up")[archive.org/details/slurrywallsasstr0000xant/page/658/mode/2up] <src39>
+ (archived #link("https://web.archive.org/web/20260518070114/https://www.masstransitmag.com/rail/infrastructure/press-release/55310767/mta-headquarters-governor-hochul-announces-second-avenue-subway-phase-2-moving-forward-with-award-of-tunneling-contract#:~:text=machines%20equipped%20with-,22%2Dfoot,-diamond%2Dstudded%20drill")[May 18, 2026]) #link("https://www.masstransitmag.com/rail/infrastructure/press-release/55310767/mta-headquarters-governor-hochul-announces-second-avenue-subway-phase-2-moving-forward-with-award-of-tunneling-contract#:~:text=machines%20equipped%20with-,22%2Dfoot,-diamond%2Dstudded%20drill")[masstransitmag.com/rail/infrastructure/press-release/55310767/mta-headquarters-governor-hochul-announces-second-avenue-subway-phase-2-moving-forward-with-award-of-tunneling-contract] <src40>
+ (archived #link("https://web.archive.org/web/20260518003215id_/https://www.mta.info/document/196361#page=18")[May 18, 2026]) #link("https://www.mta.info/document/196361#page=18")[#box[mta.info/document/196361\#page=]#box[18]] <src41>
+ (archived #link("https://web.archive.org/web/20261009155145/https://mp.weixin.qq.com/s/nJyWc3B0LYJPGPE1Up5iCA")[Oct 9, 2026]) #link("https://mp.weixin.qq.com/s/nJyWc3B0LYJPGPE1Up5iCA")[mp.weixin.qq.com/s/nJyWc3B0LYJPGPE1Up5iCA] <src42>
+ (archived #link("https://web.archive.org/web/20261010195018/https://mp.weixin.qq.com/s/4l7RbnS01yLp1p2Zdee_yA#:~:text=%E5%87%80%E8%B7%9D%E4%BB%85-,0.6m,-%EF%BC%8C%E8%80%83%E8%99%91%E6%97%A2%E6%9C%89%E7%AB%99")[Oct 10, 2026]) #link("https://mp.weixin.qq.com/s/4l7RbnS01yLp1p2Zdee_yA#:~:text=%E5%87%80%E8%B7%9D%E4%BB%85-,0.6m,-%EF%BC%8C%E8%80%83%E8%99%91%E6%97%A2%E6%9C%89%E7%AB%99")[mp.weixin.qq.com/s/4l7RbnS01yLp1p2Zdee\_yA] <src43>
+ (archived #link("https://web.archive.org/web/20261010195018/https://mp.weixin.qq.com/s/4l7RbnS01yLp1p2Zdee_yA#:~:text=%E5%9B%BD%E5%86%85%E6%89%BF%E5%8E%8B-,%E5%AF%8C%E6%B0%B4%E7%A0%82%E5%B1%82,-%E4%B8%AD%E9%A6%96%E6%AC%A1%E8%AE%BE%E8%AE%A1")[Oct 10, 2026]) #link("https://mp.weixin.qq.com/s/4l7RbnS01yLp1p2Zdee_yA#:~:text=%E5%9B%BD%E5%86%85%E6%89%BF%E5%8E%8B-,%E5%AF%8C%E6%B0%B4%E7%A0%82%E5%B1%82,-%E4%B8%AD%E9%A6%96%E6%AC%A1%E8%AE%BE%E8%AE%A1")[mp.weixin.qq.com/s/4l7RbnS01yLp1p2Zdee\_yA] <src44>
+ (archived #link("https://web.archive.org/web/20261009155055/https://mp.weixin.qq.com/s/SBoJE69QTtuc8mzZgKiWwQ")[Oct 9, 2026]) #link("https://mp.weixin.qq.com/s/SBoJE69QTtuc8mzZgKiWwQ")[mp.weixin.qq.com/s/SBoJE69QTtuc8mzZgKiWwQ] <src45>
+ (archived #link("https://web.archive.org/web/20261009155000/https://mp.weixin.qq.com/s/E93D6tELgYmRYaiNY6hhAw")[Oct 9, 2026]) #link("https://mp.weixin.qq.com/s/E93D6tELgYmRYaiNY6hhAw")[mp.weixin.qq.com/s/E93D6tELgYmRYaiNY6hhAw] <src46>
+ (archived #link("https://web.archive.org/web/20260420155225/https://urbanny.com/project/mta-second-avenue-subway-tunneling-structural-geotechnical/#:~:text=despite%20numerous%20borings.-,Ground%20freezing,-was%20determined%20as")[Apr 20, 2026]) #link("https://urbanny.com/project/mta-second-avenue-subway-tunneling-structural-geotechnical/#:~:text=despite%20numerous%20borings.-,Ground%20freezing,-was%20determined%20as")[urbanny.com/project/mta-second-avenue-subway-tunneling-structural-geotechnical/] <src47>
+ (archived #link("https://web.archive.org/web/20260512184237id_/https://transitcosts.com/wp-content/uploads/Italian_Case_Study.pdf#page=120")[May 12, 2026]) #link("https://transitcosts.com/wp-content/uploads/Italian_Case_Study.pdf#page=120")[#box[transitcosts.com/wp-content/uploads/Italian\_Case\_Study.pdf\#page=]#box[120]] <src48>
+ (archived #link("https://web.archive.org/web/20261009155007/https://mp.weixin.qq.com/s/fE7l03P3F4j28NoO6eoegA#:~:text=10%E5%8F%B7%E7%BA%BF%EF%BC%8C-,%E5%9E%82%E7%9B%B4%E8%B7%9D%E7%A6%BB1.2%E7%B1%B3,-%E3%80%82")[Oct 9, 2026]) #link("https://mp.weixin.qq.com/s/fE7l03P3F4j28NoO6eoegA#:~:text=10%E5%8F%B7%E7%BA%BF%EF%BC%8C-,%E5%9E%82%E7%9B%B4%E8%B7%9D%E7%A6%BB1.2%E7%B1%B3,-%E3%80%82")[mp.weixin.qq.com/s/fE7l03P3F4j28NoO6eoegA] <src49>
+ (archived #link("https://web.archive.org/web/20261010194846/https://mp.weixin.qq.com/s/R7QkLaX_Mt3iPXfBini8rw")[Oct 10, 2026]) #link("https://mp.weixin.qq.com/s/R7QkLaX_Mt3iPXfBini8rw")[mp.weixin.qq.com/s/R7QkLaX\_Mt3iPXfBini8rw] <src50>
+ (archived #link("https://web.archive.org/web/20261010194846/https://mp.weixin.qq.com/s/R7QkLaX_Mt3iPXfBini8rw#:~:text=%E6%96%B0%E5%9E%8B%E5%87%8F%E6%91%A9-,%E8%A7%A6%E5%8F%98%E6%B3%A5,-%E6%B5%86%E5%92%8C%E7%9B%B8%E5%BA%94")[Oct 10, 2026]) #link("https://mp.weixin.qq.com/s/R7QkLaX_Mt3iPXfBini8rw#:~:text=%E6%96%B0%E5%9E%8B%E5%87%8F%E6%91%A9-,%E8%A7%A6%E5%8F%98%E6%B3%A5,-%E6%B5%86%E5%92%8C%E7%9B%B8%E5%BA%94")[mp.weixin.qq.com/s/R7QkLaX\_Mt3iPXfBini8rw] <src51>
+ (archived #link("https://web.archive.org/web/20261010194846/https://mp.weixin.qq.com/s/R7QkLaX_Mt3iPXfBini8rw#:~:text=%E6%8E%A7%E5%88%B6%E5%9C%A8%2D-,15%EF%BD%9E5%20mm,-%E3%80%82")[Oct 10, 2026]) #link("https://mp.weixin.qq.com/s/R7QkLaX_Mt3iPXfBini8rw#:~:text=%E6%8E%A7%E5%88%B6%E5%9C%A8%2D-,15%EF%BD%9E5%20mm,-%E3%80%82")[mp.weixin.qq.com/s/R7QkLaX\_Mt3iPXfBini8rw] <src52>
+ (archived #link("https://web.archive.org/web/20261009034402/https://mmbiz.qpic.cn/mmbiz_jpg/R3QIfMDE0S8gZDEZoDp8r03hqSf32rQ8sC8poo18ZicPdd2e3RCMhCgKibrXHdwWEibmd29jWrRWxpgE8hf25f9FA/")[Oct 9, 2026]) #link("https://mmbiz.qpic.cn/mmbiz_jpg/R3QIfMDE0S8gZDEZoDp8r03hqSf32rQ8sC8poo18ZicPdd2e3RCMhCgKibrXHdwWEibmd29jWrRWxpgE8hf25f9FA/")[mmbiz.qpic.cn/mmbiz\_jpg/R3QIfMDE0S8gZDEZoDp8r03hqSf32rQ8sC8poo18ZicPdd2e3RCMhCgKibrXHdwWEibmd29jWrRWxpgE8hf25f9FA/] <src53>
+ (archived #link("https://web.archive.org/web/20261009033614/https://mmbiz.qpic.cn/mmbiz_png/ZHDc6XLp5hBdZC053hhqPT42S3vG38tCIgluQfqJmxdOIARqrQMFiaFWFeX6MNEhx8mibVnB36mrTicQicNA5Jzh0Q/")[Oct 9, 2026]) #link("https://mmbiz.qpic.cn/mmbiz_png/ZHDc6XLp5hBdZC053hhqPT42S3vG38tCIgluQfqJmxdOIARqrQMFiaFWFeX6MNEhx8mibVnB36mrTicQicNA5Jzh0Q/")[mmbiz.qpic.cn/mmbiz\_png/ZHDc6XLp5hBdZC053hhqPT42S3vG38tCIgluQfqJmxdOIARqrQMFiaFWFeX6MNEhx8mibVnB36mrTicQicNA5Jzh0Q/] <src54>
+ (archived #link("https://web.archive.org/web/20260909003054/https://en.wikipedia.org/wiki/125th_Street_%28Manhattan%29#/media/File:W125irtjeh.JPG")[Sep 9, 2026]) #link("https://en.wikipedia.org/wiki/125th_Street_%28Manhattan%29#/media/File:W125irtjeh.JPG")[#box[en.wikipedia.org/wiki/125th\_Street\_]#box[%28Manhattan]#box[%29\#/media/File:W125irtjeh.JPG]] <src55>
+ (archived #link("https://web.archive.org/web/20260512024343/https://en.wikipedia.org/wiki/72nd_Street_station_%28IRT_Broadway%E2%80%93Seventh_Avenue_Line%29#/media/File:72nd_Street_IRT_Broadway_013.JPG")[May 12, 2026]) #link("https://en.wikipedia.org/wiki/72nd_Street_station_%28IRT_Broadway%E2%80%93Seventh_Avenue_Line%29#/media/File:72nd_Street_IRT_Broadway_013.JPG")[#box[en.wikipedia.org/wiki/72nd\_Street\_station\_]#box[%28IRT\_Broadway]#box[%E2]#box[%80]#box[%93Seventh\_Avenue\_Line]#box[%29\#/media/File:72nd\_Street\_IRT\_Broadway\_013.JPG]] <src56>
+ (archived #link("https://web.archive.org/web/20260616203422/https://en.wikipedia.org/wiki/125th_Street_station_(IRT_Broadway%E2%80%93Seventh_Avenue_Line)#:~:text=The%20arch%20measures-,172%20feet,-(52%C2%A0m)%20long")[Jun 16, 2026]) #link("https://en.wikipedia.org/wiki/125th_Street_station_(IRT_Broadway%E2%80%93Seventh_Avenue_Line)#:~:text=The%20arch%20measures-,172%20feet,-(52%C2%A0m)%20long")[#box[en.wikipedia.org/wiki/125th\_Street\_station\_(IRT\_Broadway]#box[%E2]#box[%80]#box[%93Seventh\_Avenue\_Line)]] <src57>
+ (not archived: blocked-url) #link("https://www.google.com/maps/@40.8155549,-73.9580419,3a,75y,303.51h,90.96t/data=!3m7!1e1!3m5!1s435DcOmetEdoxLraSju-2Q!2e0!6shttps:%2F%2Fstreetviewpixels-pa.googleapis.com%2Fv1%2Fthumbnail%3Fcb_client%3Dmaps_sv.tactile%26w%3D900%26h%3D600%26pitch%3D-0.9596236859238161%26panoid%3D435DcOmetEdoxLraSju-2Q%26yaw%3D303.5128416340331!7i16384!8i8192!5m1!1e2?entry=ttu&g_ep=EgoyMDI2MDEyMS4wIKXMDSoASAFQAw%3D%3D")[#box[google.com/maps/\@40.8155549,]#box[-73.9580419,]#box[3a,]#box[75y,]#box[303.51h,]#box[90.96t/data=]#box[!3m7!1e1!3m5!1s435DcOmetEdoxLraSju-2Q!2e0!6shttps:]#box[%2F]#box[%2Fstreetviewpixels-pa.googleapis.com]#box[%2Fv1]#box[%2Fthumbnail]#box[%3Fcb\_client]#box[%3Dmaps\_sv.tactile]#box[%26w]#box[%3D900]#box[%26h]#box[%3D600]#box[%26pitch]#box[%3D-0.9596236859238161]#box[%26panoid]#box[%3D435DcOmetEdoxLraSju-2Q]#box[%26yaw]#box[%3D303.5128416340331!7i16384!8i8192!5m1!1e2?]#box[entry=]#box[ttu&]#box[g\_ep=]#box[EgoyMDI2MDEyMS4wIKXMDSoASAFQAw]#box[%3D]#box[%3D]] <src58>
+ (archived #link("https://web.archive.org/web/20261009034858/https://m.blog.naver.com/PostView.naver?blogId=krriblog&logNo=220778326895&proxyReferer=https:%2F%2Fwww.google.com%2F&trackingCode=external")[Oct 9, 2026]) #link("https://m.blog.naver.com/PostView.naver?blogId=krriblog&logNo=220778326895&proxyReferer=https:%2F%2Fwww.google.com%2F&trackingCode=external")[#box[m.blog.naver.com/PostView.naver?]#box[blogId=]#box[krriblog&]#box[logNo=]#box[220778326895&]#box[proxyReferer=]#box[https:]#box[%2F]#box[%2Fwww.google.com]#box[%2F&]#box[trackingCode=]#box[external]] <src59>
+ (archived #link("https://web.archive.org/web/20240512173015/https://www.issmge.org/uploads/publications/6/20/2014_075.pdf")[May 12, 2024]) #link("https://www.issmge.org/uploads/publications/6/20/2014_075.pdf")[issmge.org/uploads/publications/6/20/2014\_075.pdf] <src60>
+ (archived #link("https://web.archive.org/web/20241126224308/https://www.rocksoil.com/pdf/118_r.pdf")[Nov 26, 2024]) #link("https://www.rocksoil.com/pdf/118_r.pdf")[rocksoil.com/pdf/118\_r.pdf] <src61>
+ (not archived: not-found) #link("https://doi.org/10.1016/j.cscm.2025.e05615")[doi.org/10.1016/j.cscm.2025.e05615] <src62>
+ (archived #link("https://web.archive.org/web/20260518003215id_/https://www.mta.info/document/196361#page=39")[May 18, 2026]) #link("https://www.mta.info/document/196361#page=39")[#box[mta.info/document/196361\#page=]#box[39]] <src63>
+ (archived #link("https://web.archive.org/web/20261010195130/https://youtu.be/h6-MVzb58E4?si=rJ-vaBdp1zjrMAAn&t=137")[Oct 10, 2026]) #link("https://youtu.be/h6-MVzb58E4?si=rJ-vaBdp1zjrMAAn&t=137")[#box[youtu.be/h6-MVzb58E4?]#box[si=]#box[rJ-vaBdp1zjrMAAn&]#box[t=]#box[137]] <src64>
+ (archived #link("https://web.archive.org/web/20260908151113/https://transitcosts.com/a-better-billion.html")[Sep 8, 2026]) #link("https://transitcosts.com/a-better-billion.html")[transitcosts.com/a-better-billion.html] <src65>
+ (archived #link("https://web.archive.org/web/20260518003215id_/https://www.mta.info/document/196361#page=24")[May 18, 2026]) #link("https://www.mta.info/document/196361#page=24")[#box[mta.info/document/196361\#page=]#box[24]] <src66>
+ (archived #link("https://web.archive.org/web/20251206053156/https://www.ohla-usa.com/projects/second-avenue-subway-72nd-street-station-fit-out-finishes")[Dec 6, 2025]) #link("https://www.ohla-usa.com/projects/second-avenue-subway-72nd-street-station-fit-out-finishes")[ohla-usa.com/projects/second-avenue-subway-72nd-street-station-fit-out-finishes] <src67>
+ (archived #link("https://web.archive.org/web/20260821134859id_/https://www.mta.info/document/131306#page=12")[Aug 21, 2026]) #link("https://www.mta.info/document/131306#page=12")[#box[mta.info/document/131306\#page=]#box[12]] <src68>
+ (archived #link("https://web.archive.org/web/20260518003244/https://www.mta.info/document/179396")[May 18, 2026]) #link("https://www.mta.info/document/179396")[mta.info/document/179396] <src69>
+ (archived #link("https://web.archive.org/web/20260510175415/https://www.theurbanist.org/op-ed-how-to-close-sound-transits-35-billion-dollar-gap-without-breaking-the-system/")[May 10, 2026]) #link("https://www.theurbanist.org/op-ed-how-to-close-sound-transits-35-billion-dollar-gap-without-breaking-the-system/")[theurbanist.org/op-ed-how-to-close-sound-transits-35-billion-dollar-gap-without-breaking-the-system/] <src70>
+ (archived #link("https://web.archive.org/web/20260518003240id_/https://www.mta.info/document/114626#page=5")[May 18, 2026]) #link("https://www.mta.info/document/114626#page=5")[#box[mta.info/document/114626\#page=]#box[5]] <src71>
+ (archived #link("https://web.archive.org/web/20260930025658id_/https://transitcosts.com/wp-content/uploads/TCP_Final_Report.pdf#page=36")[Sep 30, 2026]) #link("https://transitcosts.com/wp-content/uploads/TCP_Final_Report.pdf#page=36")[#box[transitcosts.com/wp-content/uploads/TCP\_Final\_Report.pdf\#page=]#box[36]] <src72>
+ (archived #link("https://web.archive.org/web/20260930025658id_/https://transitcosts.com/wp-content/uploads/TCP_Final_Report.pdf#page=370")[Sep 30, 2026]) #link("https://transitcosts.com/wp-content/uploads/TCP_Final_Report.pdf#page=370")[#box[transitcosts.com/wp-content/uploads/TCP\_Final\_Report.pdf\#page=]#box[370]] <src73>
+ (archived #link("https://web.archive.org/web/20260518003244id_/https://www.mta.info/document/179396#page=26")[May 18, 2026]) #link("https://www.mta.info/document/179396#page=26")[#box[mta.info/document/179396\#page=]#box[26]] <src74>
+ (archived #link("https://web.archive.org/web/20260518003215id_/https://www.mta.info/document/196361#page=25")[May 18, 2026]) #link("https://www.mta.info/document/196361#page=25")[#box[mta.info/document/196361\#page=]#box[25]] <src75>
+ (archived #link("https://web.archive.org/web/20260518003215id_/https://www.mta.info/document/196361#page=27")[May 18, 2026]) #link("https://www.mta.info/document/196361#page=27")[#box[mta.info/document/196361\#page=]#box[27]] <src76>
+ (archived #link("https://web.archive.org/web/20260518003215id_/https://www.mta.info/document/196361#page=29")[May 18, 2026]) #link("https://www.mta.info/document/196361#page=29")[#box[mta.info/document/196361\#page=]#box[29]] <src77>
+ (archived #link("https://web.archive.org/web/20260512184237id_/https://transitcosts.com/wp-content/uploads/Italian_Case_Study.pdf#page=67")[May 12, 2026]) #link("https://transitcosts.com/wp-content/uploads/Italian_Case_Study.pdf#page=67")[#box[transitcosts.com/wp-content/uploads/Italian\_Case\_Study.pdf\#page=]#box[67]] <src78>
+ (archived #link("https://web.archive.org/web/20260817144244/https://www.theurbanist.org/sound-transit-reveals-new-cost-saving-measures-for-west-seattle-link/")[Aug 17, 2026]) #link("https://www.theurbanist.org/sound-transit-reveals-new-cost-saving-measures-for-west-seattle-link/")[theurbanist.org/sound-transit-reveals-new-cost-saving-measures-for-west-seattle-link/] <src79>
+ (archived #link("https://web.archive.org/web/20260518003244id_/https://www.mta.info/document/179396#page=9")[May 18, 2026]) #link("https://www.mta.info/document/179396#page=9")[#box[mta.info/document/179396\#page=]#box[9]] <src80>
+ (archived #link("https://web.archive.org/web/20251205025049id_/https://onlinepubs.trb.org/onlinepubs/tcrp/docs/tcrp100/Part7.pdf#page=67")[Dec 5, 2025]) #link("https://onlinepubs.trb.org/onlinepubs/tcrp/docs/tcrp100/Part7.pdf#page=67")[#box[onlinepubs.trb.org/onlinepubs/tcrp/docs/tcrp100/Part7.pdf\#page=]#box[67]] <src81>
+ (archived #link("https://web.archive.org/web/20260223063234/https://www.metro4milano.it/costruire-una-metropolitana/tecniche-di-costruzione/")[Feb 23, 2026]) #link("https://www.metro4milano.it/costruire-una-metropolitana/tecniche-di-costruzione/")[metro4milano.it/costruire-una-metropolitana/tecniche-di-costruzione/] <src82>
+ (archived #link("https://web.archive.org/web/20260519070421id_/https://www.mta.info/document/172206#page=6")[May 19, 2026]) #link("https://www.mta.info/document/172206#page=6")[#box[mta.info/document/172206\#page=]#box[6]] <src83>
+ (archived #link("https://web.archive.org/web/20260411224025/https://bsky.app/profile/ndhapple.bsky.social/post/3mjaivx2t3k22")[Apr 11, 2026]) #link("https://bsky.app/profile/ndhapple.bsky.social/post/3mjaivx2t3k22")[bsky.app/profile/ndhapple.bsky.social/post/3mjaivx2t3k22] <src84>
+ (archived #link("https://web.archive.org/web/20260909010353/https://www.nycsubway.org/wiki/The_Steinway_Tunnels_(1960)#Ground_Breaking_Finally_Starts")[Sep 9, 2026]) #link("https://www.nycsubway.org/wiki/The_Steinway_Tunnels_(1960)#Ground_Breaking_Finally_Starts")[nycsubway.org/wiki/The\_Steinway\_Tunnels\_(1960)\#Ground\_Breaking\_Finally\_Starts] <src85>
+ (archived #link("https://web.archive.org/web/20260827040025id_/https://hsr.ca.gov/wp-content/uploads/2025/08/2025-Project-Update-Report-SUP-FINAL-081925-A11Y.pdf#page=91")[Aug 27, 2026]) #link("https://hsr.ca.gov/wp-content/uploads/2025/08/2025-Project-Update-Report-SUP-FINAL-081925-A11Y.pdf#page=91")[#box[hsr.ca.gov/wp-content/uploads/2025/08/2025-Project-Update-Report-SUP-FINAL-081925-A11Y.pdf\#page=]#box[91]] <src86>
+ (archived #link("https://web.archive.org/web/20260711145153id_/https://hsr.ca.gov/wp-content/uploads/2026/02/2026-HSR-Draft-Business-Plan-02282026.pdf#page=44")[Jul 11, 2026]) #link("https://hsr.ca.gov/wp-content/uploads/2026/02/2026-HSR-Draft-Business-Plan-02282026.pdf#page=44")[#box[hsr.ca.gov/wp-content/uploads/2026/02/2026-HSR-Draft-Business-Plan-02282026.pdf\#page=]#box[44]] <src87>
+ (archived #link("https://web.archive.org/web/20260821170758/https://www.youtube.com/live/syjWBXSAbyM?t=2940s")[Aug 21, 2026]) #link("https://www.youtube.com/live/syjWBXSAbyM?t=2940s")[#box[youtube.com/live/syjWBXSAbyM?]#box[t=]#box[2940s]] <src88>
+ (archived #link("https://web.archive.org/web/20251112044545/https://www.mlit.go.jp/common/001382429.pdf")[Nov 12, 2025]) #link("https://www.mlit.go.jp/common/001382429.pdf")[mlit.go.jp/common/001382429.pdf] <src89>
+ (archived #link("https://web.archive.org/web/20260518003215id_/https://www.mta.info/document/196361#page=36")[May 18, 2026]) #link("https://www.mta.info/document/196361#page=36")[#box[mta.info/document/196361\#page=]#box[36]] <src90>
+ (not archived: not-found) #link("https://media.discordapp.net/attachments/1299887947335602177/1465474065421828273/Screenshot_2026-01-26_at_5.23.25_PM.png?ex=69793c94&is=6977eb14&hm=09f30fcd5aa50cbdcea00cf5c1c9586fe26c6d454275dbd35942a7febdac7a58")[#box[media.discordapp.net/attachments/1299887947335602177/1465474065421828273/Screenshot\_2026-01-26\_at\_5.23.25\_PM.png?]#box[ex=]#box[69793c94&]#box[is=]#box[6977eb14&]#box[hm=]#box[09f30fcd5aa50cbdcea00cf5c1c9586fe26c6d454275dbd35942a7febdac7a58]] <src91>
+ (archived #link("https://web.archive.org/web/20260908151113/https://transitcosts.com/transit-costs-study-final-report/#:~:text=Subway%2C%20it%20was-,21%25,-.%20Moreover%2C%20this%20is")[Sep 8, 2026]) #link("https://transitcosts.com/transit-costs-study-final-report/#:~:text=Subway%2C%20it%20was-,21%25,-.%20Moreover%2C%20this%20is")[transitcosts.com/transit-costs-study-final-report/] <src92>
+ (archived #link("https://web.archive.org/web/20260819134125/https://transitcosts.com/wp-content/uploads/Istanbul_Case_Study.pdf")[Aug 19, 2026]) #link("https://transitcosts.com/wp-content/uploads/Istanbul_Case_Study.pdf")[transitcosts.com/wp-content/uploads/Istanbul\_Case\_Study.pdf] <src93>
+ (archived #link("https://web.archive.org/web/20250711075929id_/https://www.transit.dot.gov/sites/fta.dot.gov/files/2022-05/OP40-Risk-Contingency-Review-Mar-2022.pdf#page=62")[Jul 11, 2025]) #link("https://www.transit.dot.gov/sites/fta.dot.gov/files/2022-05/OP40-Risk-Contingency-Review-Mar-2022.pdf#page=62")[#box[transit.dot.gov/sites/fta.dot.gov/files/2022-05/OP40-Risk-Contingency-Review-Mar-2022.pdf\#page=]#box[62]] <src94>
+ (archived #link("https://web.archive.org/web/20260518045753id_/https://www.mta.info/document/167606#page=33")[May 18, 2026]) #link("https://www.mta.info/document/167606#page=33")[#box[mta.info/document/167606\#page=]#box[33]] <src95>
+ (archived #link("https://web.archive.org/web/20260623220918/https://nypost.com/2023/12/08/metro/mta-needs-extra-1b-for-non-pedestrian-expansions-as-drivers-face-congestion-fee/")[Jun 23, 2026]) #link("https://nypost.com/2023/12/08/metro/mta-needs-extra-1b-for-non-pedestrian-expansions-as-drivers-face-congestion-fee/")[nypost.com/2023/12/08/metro/mta-needs-extra-1b-for-non-pedestrian-expansions-as-drivers-face-congestion-fee/] <src96>
+ (archived #link("https://web.archive.org/web/20261009034220/https://www.flickr.com/photos/loganhicks/4490800374/in/photostream/")[Oct 9, 2026]) #link("https://www.flickr.com/photos/loganhicks/4490800374/in/photostream/")[flickr.com/photos/loganhicks/4490800374/in/photostream/] <src97>
+ (archived #link("https://web.archive.org/web/20260518115446/https://www.mta.info/press-release/icymi-governor-hochul-proposes-major-investment-hudson-valley-rail-service-part-of")[May 18, 2026]) #link("https://www.mta.info/press-release/icymi-governor-hochul-proposes-major-investment-hudson-valley-rail-service-part-of")[mta.info/press-release/icymi-governor-hochul-proposes-major-investment-hudson-valley-rail-service-part-of] <src98>
+ (archived #link("https://web.archive.org/web/20261010195152id_/https://bqrail.substack.com/api/v1/file/e01c0e72-8526-4748-879c-5ac271ca3c06.pdf#page=46")[Oct 10, 2026]) #link("https://bqrail.substack.com/api/v1/file/e01c0e72-8526-4748-879c-5ac271ca3c06.pdf#page=46")[#box[bqrail.substack.com/api/v1/file/e01c0e72-8526-4748-879c-5ac271ca3c06.pdf\#page=]#box[46]] <src99>
+ (archived #link("https://web.archive.org/web/20260518003244id_/https://www.mta.info/document/179396#page=20")[May 18, 2026]) #link("https://www.mta.info/document/179396#page=20")[#box[mta.info/document/179396\#page=]#box[20]] <src100>
+ (archived #link("https://web.archive.org/web/20260413015629/https://londonreconnections.com/rem-part-deux-montreals-new-automated-metro-expands/#:~:text=depth%20in%20only-,19%20seconds,-from%20door%20closing")[Apr 13, 2026]) #link("https://londonreconnections.com/rem-part-deux-montreals-new-automated-metro-expands/#:~:text=depth%20in%20only-,19%20seconds,-from%20door%20closing")[londonreconnections.com/rem-part-deux-montreals-new-automated-metro-expands/] <src101>
+ (archived #link("https://web.archive.org/web/20260207122304/https://pedestrianobservations.com/wp-content/uploads/2025/06/1000024411.jpg")[Feb 7, 2026]) #link("https://pedestrianobservations.com/wp-content/uploads/2025/06/1000024411.jpg")[pedestrianobservations.com/wp-content/uploads/2025/06/1000024411.jpg] <src102>
+ (archived #link("https://web.archive.org/web/20260820113035/https://londonreconnections.com/content/images/2026/01/diagram-station-edouard-montpetit-REM.png")[Aug 20, 2026]) #link("https://londonreconnections.com/content/images/2026/01/diagram-station-edouard-montpetit-REM.png")[londonreconnections.com/content/images/2026/01/diagram-station-edouard-montpetit-REM.png] <src103>
+ (archived #link("https://web.archive.org/web/20260531195109id_/https://future.mta.info/documents/20-YearNeedsAssessment_ReportandAppendix.pdf#page=188")[May 31, 2026]) #link("https://future.mta.info/documents/20-YearNeedsAssessment_ReportandAppendix.pdf#page=188")[#box[future.mta.info/documents/20-YearNeedsAssessment\_ReportandAppendix.pdf\#page=]#box[188]] <src104>
+ (archived #link("https://web.archive.org/web/20260819134125/https://docs.google.com/spreadsheets/d/16GoHcbW-eVzHUUP_XCWVXS1s_i3ZBnmZh4kvdSX7muU/edit?gid=1828904092#gid=1828904092")[Aug 19, 2026]) #link("https://docs.google.com/spreadsheets/d/16GoHcbW-eVzHUUP_XCWVXS1s_i3ZBnmZh4kvdSX7muU/edit?gid=1828904092#gid=1828904092")[#box[docs.google.com/spreadsheets/d/16GoHcbW-eVzHUUP\_XCWVXS1s\_i3ZBnmZh4kvdSX7muU/edit?]#box[gid=]#box[1828904092\#gid=]#box[1828904092]] <src105>
+ (archived #link("https://web.archive.org/web/20260512184232id_/https://transitcosts.com/wp-content/uploads/Sweden_Case_Study.pdf#page=40")[May 12, 2026]) #link("https://transitcosts.com/wp-content/uploads/Sweden_Case_Study.pdf#page=40")[#box[transitcosts.com/wp-content/uploads/Sweden\_Case\_Study.pdf\#page=]#box[40]] <src106>
+ (archived #link("https://web.archive.org/web/20260518003244id_/https://www.mta.info/document/179396#page=25")[May 18, 2026]) #link("https://www.mta.info/document/179396#page=25")[#box[mta.info/document/179396\#page=]#box[25]] <src107>
+ (archived #link("https://web.archive.org/web/20260819134125id_/https://transitcosts.com/wp-content/uploads/Istanbul_Case_Study.pdf#page=72")[Aug 19, 2026]) #link("https://transitcosts.com/wp-content/uploads/Istanbul_Case_Study.pdf#page=72")[#box[transitcosts.com/wp-content/uploads/Istanbul\_Case\_Study.pdf\#page=]#box[72]] <src108>
+ (archived #link("https://web.archive.org/web/20260822120640/http://stations.albertguillaumes.cat/")[Aug 22, 2026]) #link("http://stations.albertguillaumes.cat/")[stations.albertguillaumes.cat/] <src109>
+ (archived #link("https://web.archive.org/web/20230405012348id_/https://transitinnovation.org/wp-content/uploads/2019/12/R211%20Tech%20Spec.pdf#page=50")[Apr 5, 2023]) #link("https://transitinnovation.org/wp-content/uploads/2019/12/R211%20Tech%20Spec.pdf#page=50")[#box[transitinnovation.org/wp-content/uploads/2019/12/R211]#box[%20Tech]#box[%20Spec.pdf\#page=]#box[50]] <src110>
+ (archived #link("https://web.archive.org/web/20230405012348/https://transitinnovation.org/wp-content/uploads/2019/12/R211%20Tech%20Spec.pdf")[Apr 5, 2023]) #link("https://transitinnovation.org/wp-content/uploads/2019/12/R211%20Tech%20Spec.pdf")[#box[transitinnovation.org/wp-content/uploads/2019/12/R211]#box[%20Tech]#box[%20Spec.pdf]] <src111>
+ (archived #link("https://web.archive.org/web/20251223020221/https://link.nfpa.org/free-access/publications/130/2026")[Dec 23, 2025]) #link("https://link.nfpa.org/free-access/publications/130/2026")[link.nfpa.org/free-access/publications/130/2026] <src112>
]
