# Regions of Interest (ROIs)
Each region of interest is an area of data that the user is interested in examining. This can include things such as where the car starts on the track, when the car hits a traffic jam, when the car hits construction, etc. 

Pydre uses csv files to define three types of ROIS: temporal, spatial, and rectangular.


# Time ROI
Time ROIs are used to define groups of data according to given time ranges. Any of the three time data columns can be
used: DatTime, SimTime, or MediaTime. If no column name is given, then DatTime is used by default.

## General Time ROIS
The time ROI file `.csv` is formatted as below:

| ROI          | time_start     | time_end     | 
|--------------|----------------|--------------|
| _ROI name 1_ | _start time 1_ | _end time 1_ | 
| _ROI name 2_ | _start time 2_ | _end time 2_ |
| ...          | ...            | ...          | 
| _ROI name N_ | _start time N_ | _end time N_ |

Use the exact headers `ROI`, `time_start` and `time_end` in any order. Enter each
timestamp in its own cell as seconds, `mm:ss` or `hh:mm:ss`. For example,
`Approach,10.5,00:30` selects the interval from 10.5 seconds up to 30 seconds.

By default, every time ROI applies to every data file.
!!! note
    If the error lists missing columns, check the project filename and the
    comma delimiter against the headers Pydre found. A row number counts CSV
    records, with the header as row 1. Required cells cannot be blank.

## Specific Time ROIs
Time ROIs can also be specified to match any metadata value and only apply ROIs to certain data files. Multiple metadata
values can be used to filter the ROIs. The specific time ROI format is below:

| ROI          | time_start     | time_end     | metadata_col 1       | metadata_col 2       |
|--------------|----------------|--------------|----------------------|----------------------|
| _ROI name 1_ | _start time 1_ | _end time 1_ | _metadata 1 value 1_ | _metadata 2 value 1_ |
| _ROI name 2_ | _start time 2_ | _end time 2_ | _metadata 1 value 2_ | _metadata 2 value 2_ |
| ...          | ...            | ...          | ...                  | ...                  |
| _ROI name N_ | _start time N_ | _end time N_ | _metadata 1 value 2_ | _metadata 2 value 3_ |

# Space ROI

Spatial definitions require `ROI`, `X1`, `X2`, `Y1` and `Y2`. Unlike time ROI
headers, these names are case-insensitive. Provide a name and four numeric
coordinates for each region.


| ROI        | X1      | Y1      | X2      | Y2      |
|------------|---------|---------|---------|---------|
| _ROI name_ | _min x_ | _min y_ | _max x_ | _max y_ |
| _ROI name_ | _min x_ | _min y_ | _max x_ | _max y_ |
| ...        | ...     | ...     | ...     | ...     |
| _ROI name_ | _min x_ | _min y_ | _max x_ | _max y_ |
  

!!! note
    -Z corresponds to positive X, and if Y is 0 in the WRL file, set Y1 = -100, Y2 = 100.
  
The ROI will consist of the area inside the max_y - min_y and the max_x - min_x.
  
For an example file, look at spatial_rois.csv in the main pydre folder.  Once the ROI csv file has been generated, reference it in the project file to perform the function calculations only on the regions of interest specified by the x and y coordinates in this csv file.



# Column ROI

Column ROIS are used to define groups of data according to given column values. They are defined in the project file using the following format:

```toml
[rois.roi1]
type = "column"
columnname = "CriticalEventNum"
```

In the above example, the ROI is defined by the values in the column "CriticalEventNum". Each ROI will consist of all the rows in the data that have the same value in the "CriticalEventNum" column. These rows do not need to be contiguous in the data file. 
