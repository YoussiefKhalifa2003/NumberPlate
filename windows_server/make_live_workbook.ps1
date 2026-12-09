# Builds "Plates live data.xlsx": an Excel view of the data our model learns from, that refreshes itself.
#
# The desk writes two files whenever our model retrains (data\live\ in the NumberPlate folder):
#   plates_live_data.csv   every auction sale and every priced marketplace listing, with the market's reading
#   plates_live_model.csv  when the model last learnt, from how much, and how close it gets
# This workbook reads them through Power Query, refreshes when it opens and then every minute while it is open,
# so it can stay open on a screen and keep up by itself. Nothing in it is typed by hand: run this script again to
# rebuild it.
#
#   powershell -ExecutionPolicy Bypass -File make_live_workbook.ps1

$ErrorActionPreference = 'Stop'
$DataDir = 'C:\Users\y.khalifa\Desktop\NumberPlate\data\live'
$OutDir = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Plates'
$OutFile = Join-Path $OutDir 'Plates live data.xlsx'
New-Item -ItemType Directory -Force $OutDir | Out-Null

function Get-Query([string]$file, [string]$types) {
    $path = Join-Path $DataDir $file
    return @"
let
    Source = Csv.Document(File.Contents("$path"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(Headers, {$types})
in
    Typed
"@
}

$dataTypes = '{"Plate", Int64.Type}, {"Digits", Int64.Type}, {"Price (AED)", Int64.Type}, {"Market reading (AED)", Int64.Type}, {"Date", type date}'
$modelTypes = '{"What", type text}, {"Now", type text}'

$xl = New-Object -ComObject Excel.Application
$xl.Visible = $false
$xl.DisplayAlerts = $false
try {
    $wb = $xl.Workbooks.Add()
    while ($wb.Worksheets.Count -lt 2) { $wb.Worksheets.Add([Type]::Missing, $wb.Worksheets.Item($wb.Worksheets.Count)) | Out-Null }

    $sheets = @(
        @{ Sheet = 'Live data'; Query = 'Live data'; Table = 'LiveData'; M = (Get-Query 'plates_live_data.csv' $dataTypes) },
        @{ Sheet = 'Model'; Query = 'Model'; Table = 'ModelNow'; M = (Get-Query 'plates_live_model.csv' $modelTypes) }
    )
    $i = 1
    foreach ($s in $sheets) {
        $wb.Queries.Add($s.Query, $s.M) | Out-Null
        $ws = $wb.Worksheets.Item($i)
        $ws.Name = $s.Sheet
        $conn = "OLEDB;Provider=Microsoft.Mashup.OleDb.1;Data Source=`$Workbook`$;Location=`"$($s.Query)`";Extended Properties=`"`""
        $lo = $ws.ListObjects.Add(0, $conn, [Type]::Missing, 1, $ws.Range('A1'))
        $lo.Name = $s.Table
        $lo.TableStyle = 'TableStyleMedium7'
        $qt = $lo.QueryTable
        $qt.CommandType = 2
        $qt.CommandText = "SELECT * FROM [$($s.Query)]"
        $qt.RowNumbers = $false
        $qt.FillAdjacentFormulas = $false
        $qt.PreserveFormatting = $true
        $qt.RefreshOnFileOpen = $true
        $qt.BackgroundQuery = $false
        $qt.RefreshStyle = 1
        $qt.SavePassword = $false
        $qt.SaveData = $true
        $qt.AdjustColumnWidth = $true
        $qt.PreserveColumnInfo = $true
        $qt.Refresh($false) | Out-Null
        $qt.BackgroundQuery = $true
        $qt.RefreshPeriod = 1
        $i += 1
    }

    # money with thousands separators, dates as dates
    $data = $wb.Worksheets.Item('Live data').ListObjects.Item('LiveData')
    foreach ($col in 'Price (AED)', 'Market reading (AED)') { $data.ListColumns.Item($col).DataBodyRange.NumberFormat = '#,##0' }
    $data.ListColumns.Item('Date').DataBodyRange.NumberFormat = 'yyyy-mm-dd'
    $wb.Worksheets.Item('Model').Columns.Item(1).ColumnWidth = 46
    $wb.Worksheets.Item('Model').Columns.Item(2).ColumnWidth = 28

    foreach ($c in @($wb.Connections)) {
        $c.OLEDBConnection.RefreshOnFileOpen = $true
        $c.OLEDBConnection.BackgroundQuery = $true
        $c.OLEDBConnection.RefreshPeriod = 1
    }
    $wb.Worksheets.Item('Live data').Activate()
    if (Test-Path $OutFile) { Remove-Item $OutFile -Force }
    $wb.SaveAs($OutFile, 51)
    $wb.Close($false)
    Write-Output "written: $OutFile"
} finally {
    $xl.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($xl) | Out-Null
}
