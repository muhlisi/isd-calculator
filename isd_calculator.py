from PyQt5 import QtCore, QtWidgets, QtGui
from PyQt5.QtCore import QObject, QThread, pyqtSignal
from PyQt5 import uic
import sys, time

from geopandas import GeoDataFrame, sjoin
from shapely import *
import shapely.wkt
from pandas import read_csv
import math
import os
import numpy as np
import geopy.distance
from random import randint
from time import sleep
from datetime import datetime

import warnings
warnings.filterwarnings('ignore')


class Worker(QObject):
    finished = pyqtSignal()
    progress = pyqtSignal(int)
    progress_dua = pyqtSignal(str)

    def run(self, info):
        source_path = info[0]
        site_id = info[1]
        cell_id = info[2]
        azimuth = info[3]
        lat = info[4]
        lon = info[5]
        beamwidth_value = info[6]
        radius_value = float(info[7]*1000)

        def make_sector(lon, lat, azimuth, beamwidth, radius,  per_loop, counter, steps=20):
            pbar_value = 11 + (counter * per_loop)
            self.progress.emit(pbar_value)
            # steps is for curved level, the lower, the less curved
            try:
                center = Point(float(lon), float(lat))
                start_angle = float(azimuth)-(float(beamwidth)/2)
                end_angle = float(azimuth)+(float(beamwidth)/2)
                radius = float(radius)
                
                # pengali is multiplier to change unit to meters, user input in meters default
                pengali = 9.05797/(10 ** 6)
                radius = radius * pengali
                
                def polar_point(origin_point, angle,  distance):
                    return [origin_point.x + math.sin(math.radians(angle)) * distance, origin_point.y + math.cos(math.radians(angle)) * distance]
            
                if start_angle > end_angle:
                    start_angle = start_angle - 360
                else:
                    pass
                step_angle_width = (end_angle-start_angle) / steps
                sector_width = (end_angle-start_angle) 
                segment_vertices = []

                segment_vertices.append(polar_point(center, 0,0))
                segment_vertices.append(polar_point(center, start_angle,radius))

                for z in range(1, steps):
                    segment_vertices.append((polar_point(center, start_angle + z * step_angle_width,radius)))
                segment_vertices.append(polar_point(center, start_angle+sector_width,radius))
                segment_vertices.append(polar_point(center, 0,0))
                return Polygon(segment_vertices)
            except:
                return None

        def make_point(lat, lon, per_loop, counter):
            pbar_value = 51 + (counter * per_loop)
            self.progress.emit(pbar_value)
            try:
                x = float(lon)
                y = float(lat)
                point = Point(x, y)
                return point
            except:
                return None

        def measure_distance_between_point(src_lat, src_lon, tgt_lat, tgt_lon, per_loop, counter):
            pbar_value = 71 + (counter * per_loop)
            self.progress.emit(pbar_value)
            try:
                source = (float(src_lat), float(src_lon))
                target = (float(tgt_lat), float(tgt_lon))
                jarak = geopy.distance.geodesic(source, target).m
                return round(jarak, 2)
            except:
                return None

        self.progress_dua.emit("Mulai proses..")
        self.progress.emit(1)

        df_polygon = read_csv(source_path)
        df_point = read_csv(source_path)

        self.progress.emit(randint(2,4))

        # fix unicode if any unicode
        for columns in df_polygon.items():
            if 'object' in str(df_polygon[columns[0]].dtype):
                df_polygon[columns[0]] = df_polygon[columns[0]].str.normalize('NFKD')
        
        self.progress.emit(randint(5,7))

        # fix unicode if any unicode
        for columns in df_point.items():
            if 'object' in str(df_point[columns[0]].dtype):
                df_point[columns[0]] = df_point[columns[0]].str.normalize('NFKD')
        
        df_polygon.drop_duplicates(inplace=True)
        df_point.drop_duplicates(inplace=True)

        self.progress.emit(randint(7,10))

        # counter
        df_polygon['counter'] = df_polygon.index
        df_point['counter'] = df_point.index

        row_number = len(df_point.index)
        per_loop_poly = 1 / (row_number / 30)
        per_loop_point = 1 / (row_number / 20)

        df_polygon.loc[:, 'geometry'] = df_polygon.apply(lambda x: make_sector(x[lon], x[lat], x[azimuth], beamwidth_value, radius_value, per_loop_poly, x['counter']), axis=1)
        gdf_polygon = GeoDataFrame(df_polygon, crs='epsg:4326', geometry='geometry')

        gdf_polygon.drop(columns=['counter'], inplace=True)

        df_point.loc[:, 'geometry'] = df_point.apply(lambda x: make_point(x[lat], x[lon], per_loop_point, x['counter']), axis=1)
        gdf_point = GeoDataFrame(df_point, crs='epsg:4326', geometry='geometry')

        gdf_point.drop(columns=['counter'], inplace=True)

        df_geo = sjoin(gdf_polygon, gdf_point[[site_id, lat, lon, 'geometry']],
                    how="left",
                    predicate="intersects",
                    lsuffix="left",
                    rsuffix="right")
        
        # Delete rows where the city is Chicago
        # df = df.drop(df[df['city'] == 'Chicago'].index)
        df_geo = df_geo[df_geo[f'{site_id}_left'] != df_geo[f'{site_id}_right']]
        # df_geo = df_geo[df_geo.index != df_geo.index_right]

        df_geo.drop(columns=['index_right'], inplace=True)
        df_geo.drop_duplicates(inplace=True)
        df_geo.reset_index(inplace=True)
        df_geo.drop(columns=['index', 'geometry'], inplace=True)

        df_geo['counter'] = df_geo.index
        row_number = len(df_geo.index)
        per_loop_geo = 1 / (row_number / 20)

        df_geo.loc[:, 'cal_dis'] = df_geo.apply(lambda x: measure_distance_between_point(x[f'{lat}_left'], x[f'{lon}_left'], x[f'{lat}_right'], x[f'{lon}_right'], per_loop_geo, x['counter']), axis=1)
        df_geo = df_geo.astype({'cal_dis': float})

        df_geo.drop(columns=['counter'], inplace=True)

        # rank by group (cell_id) untuk jark
        df_geo["rank"] = df_geo.groupby(cell_id)["cal_dis"].rank(method="dense", ascending=True)

        # drop rank diatas 3
        df_geo.drop(df_geo[(df_geo['rank'] > 3)].index, inplace=True)

        df_geo['cek_duplicates'] = df_geo[cell_id].duplicated()

        # drop cell_id yang duplicated dan distance = 0. (Intersect diri sendiri)
        # df_geo.drop(df_geo[(df_geo['cek_duplicates'] == True) & (df_geo['cal_dis'] == 0)].index, inplace=True)

        df_geo = df_geo.sort_values([cell_id, 'rank'], ascending=[True, True])

        # df_geo_filter = df_geo[df_geo['rank'] == 1]

        self.progress.emit(randint(91,95))

        df = df_point.drop(columns=['counter', 'geometry'])

        columns_name = ['nr_siteid_1', 'nr_siteid_2', 'nr_siteid_3', 'nr_dis_1', 'nr_dis_2', 'nr_dis_3']

        df = df.merge(df_geo[df_geo['rank'] == 1][[cell_id, f'{site_id}_right', 'cal_dis']], left_on=[cell_id], right_on=[cell_id], how='left')
        # rename last 2 columns
        df.rename(columns={df.columns.values[-1]: columns_name[3], df.columns.values[-2] : columns_name[0]}, inplace=True)

        df = df.merge(df_geo[df_geo['rank'] == 2][[cell_id, f'{site_id}_right', 'cal_dis']], left_on=[cell_id], right_on=[cell_id], how='left')
        # rename last 2 columns
        df.rename(columns={df.columns.values[-1]: columns_name[4], df.columns.values[-2] : columns_name[1]}, inplace=True)

        df = df.merge(df_geo[df_geo['rank'] == 3][[cell_id, f'{site_id}_right', 'cal_dis']], left_on=[cell_id], right_on=[cell_id], how='left')
        # rename last 2 columns
        df.rename(columns={df.columns.values[-1]: columns_name[5], df.columns.values[-2] : columns_name[2]}, inplace=True)

        self.progress.emit(randint(96, 99))

        # rearrange column
        df_columns_name = list(df.columns.values)
        df_columns_name_min_six = df_columns_name[:len(df_columns_name)-6]

        rearrange_columns = df_columns_name_min_six + columns_name
        
        df = df.loc[:, rearrange_columns]

        target_path = source_path.replace(".csv", f"_result_{randint(11,99)}.csv")
        df.to_csv(target_path, index=False)

        self.progress_dua.emit(f"Proses selesai.")
        self.progress_dua.emit(f"Hasil disimpan di --> {target_path}")
        folder_result = os.path.dirname(target_path)
        os.startfile(folder_result)
        
        self.progress.emit(100)

        del df_point
        del df
        del df_geo
        del df_polygon
        
        self.finished.emit()


class ISD_Calculator(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        # self.setFixedSize(431, 588)
        self.ui = uic.loadUi('resources/isd_calculator_app.ui', self)
        icon = QtGui.QIcon()
        icon.addPixmap(QtGui.QPixmap("resources/icon.png"), QtGui.QIcon.Normal, QtGui.QIcon.Off)
        self.setWindowIcon(icon)
        self.setFixedSize(431, 601)
        
        # file address
        self.text_file_address.clear()
        self.text_file_address.setReadOnly(True)

        # set doublespinbox
        self.dsb_beamwidth.setValue(90)
        self.dsb_radius.setValue(6)

        # set value pbar
        self.pbar.setValue(0)

        # button close
        self.button_close.clicked.connect(self.close_window)

        # button
        self.button_open_file.clicked.connect(self.open_file)
        self.button_run.clicked.connect(self.runLongTask)
    
    def close_window(self):
        self.close()
    
    def open_file(self):
        list_combox = [self.combox_siteid, self.combox_cellid, self.combox_az, self.combox_lat, self.combox_lon]
        # clear combox
        for combox in list_combox:
            combox.clear()

        # clear address bar
        self.text_file_address.clear()

        # open file and get address of the file
        file_path, file_filter = QtWidgets.QFileDialog.getOpenFileName(self, caption="Open GCELL CSV File", directory="", filter="CSV File (*.csv)")  #options=QtWidgets.QFileDialog.DontUseNativeDialog
        if not file_path:
            return
        
        self.text_file_address.setText(file_path)
        
        # read file by pandas
        df = read_csv(file_path)
        cols_ori = list(df)
        cols_lower = [x.lower() for x in cols_ori]

        # try autofill combox
        list_keyword = ['site', 'cell_id', 'azim', 'lat', 'lon']
        for (key, combox) in zip(list_keyword, list_combox):
            find_key_in_list = [x for x in cols_lower if key in x]
            if find_key_in_list:
                index = cols_lower.index(find_key_in_list[0])
                combox.addItems(cols_ori)
                combox.setCurrentIndex(index)
            else:
                combox.addItem('')
                combox.addItems(cols_ori)

    def runLongTask(self):
        # populate variable
        source_path = self.text_file_address.text()
        site_id = self.combox_siteid.currentText()
        cell_id = self.combox_cellid.currentText()
        azimuth = self.combox_az.currentText()
        lat = self.combox_lat.currentText()
        lon = self.combox_lon.currentText()
        beamwidth_value = self.dsb_beamwidth.value()
        radius_value = self.dsb_radius.value()
        info = [source_path, site_id, cell_id, azimuth, lat, lon, beamwidth_value, radius_value]

        for combox in info[:6]:
            if combox == '':
                self.text_logging.append(f'{datetime.now().strftime("%Y-%m-%d, %H:%M:%S")} - Menu dropdown ada yang belum dipilih..')
                return
        
        if self.dsb_beamwidth.value() < 10 or self.dsb_beamwidth.value() > 180:
            self.text_logging.append(f'{datetime.now().strftime("%Y-%m-%d, %H:%M:%S")} - Beamwidth minimal 10deg dan maksimal 180deg..')
            return
        if self.dsb_radius.value() < 0.2 or self.dsb_radius.value() > 50:
            self.text_logging.append(f'{datetime.now().strftime("%Y-%m-%d, %H:%M:%S")} - Radius minimal 0.2 km dan maksimal 50km..')
            return

        # Step 2: Create a QThread object
        self.thread = QThread()
        # Step 3: Create a worker object
        self.worker = Worker()
        # Step 4: Move worker to the thread
        self.worker.moveToThread(self.thread)
        # Step 5: Connect signals and slots
        self.thread.started.connect(lambda:self.worker.run(info))
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.worker.progress.connect(self.reportProgress)
        self.worker.progress_dua.connect(self.reportProgress_dua)
        # Step 6: Start the thread
        self.thread.start()

        # Final resets
        self.button_run.setEnabled(False)
        self.thread.finished.connect(
            lambda: self.button_run.setEnabled(True)
        )
        self.thread.finished.connect(
            lambda: self.pbar.setValue(0)# self.stepLabel.setText("Long-Running Step: 0")
        )

    def reportProgress(self, counter):
        self.pbar.setValue(counter)
    
    def reportProgress_dua(self, text):
        self.text_logging.append(f'{datetime.now().strftime("%Y-%m-%d, %H:%M:%S")} - {text}')
        

app = QtWidgets.QApplication(sys.argv)
mainWindow = ISD_Calculator()
mainWindow.show()
sys.exit(app.exec_())